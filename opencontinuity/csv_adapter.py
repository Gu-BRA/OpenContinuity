"""Strict, resource-bounded CSV adapter for two explicit locale profiles."""
import csv
import hashlib
import io
import os
import stat
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from .models import CsvProfile, Dataset, InputIssue, Observation, ParseLimits

FIELDS = frozenset(("record_id", "type", "observed_at", "value", "unit"))
UNITS = {"body_mass": "kg", "body_fat_percentage": "%"}
# Explicitly accepted unit equivalences per canonical unit. Each accepted unit
# maps to an exact Decimal factor; conversion is exact and declared, never
# inferred from locale or context. Only lb (mass) is covered so far; anything
# else stays unsupported until declared here and tested.
UNIT_FACTORS = {"body_mass": {"kg": Decimal(1), "lb": Decimal("2.2046226218")},
                "body_fat_percentage": {"%": Decimal(1)}}
DECIMAL_POINT = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?")
DECIMAL_COMMA = re.compile(r"[+-]?[0-9]+(?:,[0-9]+)?")
TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)


class CsvInputError(ValueError):
    """Fatal input or structure failure; processing must not pass."""


def _parse_observation(fields: dict[str, str], profile: CsvProfile, row: int) -> Observation | InputIssue:
    record_id = fields["record_id"]
    if not record_id or record_id != record_id.strip() or any(ord(char) < 32 or ord(char) == 127 for char in record_id):
        return InputIssue(row, "invalid_identity")
    kind, unit = fields["type"], fields["unit"]
    if kind not in UNITS:
        return InputIssue(row, "unsupported_type", "unsupported")
    raw_value = fields["value"]
    pattern = DECIMAL_COMMA if profile == CsvProfile.DECIMAL_COMMA else DECIMAL_POINT
    if not pattern.fullmatch(raw_value) or len(raw_value) > 100:
        return InputIssue(row, "invalid_value")
    raw_timestamp = fields["observed_at"]
    # RFC 3339's -00:00 means unknown offset, not known UTC.
    if not TIMESTAMP.fullmatch(raw_timestamp) or raw_timestamp.endswith("-00:00"):
        return InputIssue(row, "invalid_timestamp")
    try:
        observed_at = datetime.fromisoformat(raw_timestamp).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return InputIssue(row, "invalid_timestamp")
    value = Decimal(raw_value.replace(",", ".") if profile == CsvProfile.DECIMAL_COMMA else raw_value)
    factors = UNIT_FACTORS.get(kind, {})
    if unit not in factors:
        return InputIssue(row, "unsupported_unit", "unsupported")
    converted = unit != UNITS[kind]
    if converted:
        value = value * factors[unit]
    return Observation(record_id, kind, observed_at, value, unit, raw_timestamp, raw_value, row,
                       unit_converted=converted)


def _validate_quoting(text: str, delimiter: str) -> None:
    """Reject quotes in unquoted fields, including cases csv.reader accepts."""
    start, unquoted, quoted, after_quote = range(4)
    state = start
    separators = {delimiter, "\r", "\n"}
    for char in text:
        if state == start:
            if char == '"':
                state = quoted
            elif char not in separators:
                state = unquoted
        elif state == unquoted:
            if char == '"':
                raise CsvInputError("CSV contains malformed quoting.")
            if char in separators:
                state = start
        elif state == quoted:
            if char == '"':
                state = after_quote
        elif state == after_quote:
            if char == '"':
                state = quoted
            elif char in separators:
                state = start
            else:
                raise CsvInputError("CSV contains malformed quoting.")
    if state == quoted:
        raise CsvInputError("CSV contains malformed quoting.")


def _read_regular_file(path: Path, max_bytes: int) -> bytes:
    """Accept only regular files and avoid blocking on replaced POSIX FIFOs."""
    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise CsvInputError("Input must be a regular file.")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(path, flags)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise CsvInputError("Input must be a regular file.")
            with os.fdopen(fd, "rb", closefd=False) as input_file:
                return input_file.read(max_bytes + 1)
        finally:
            os.close(fd)
    except OSError as exc:
        raise CsvInputError("Unable to read input file; check that it exists and is readable.") from exc


def parse_csv(path: Path, profile: CsvProfile, *, limits: ParseLimits | None = None) -> Dataset:
    """Read a bounded UTF-8 CSV without modifying it; account for every row.

    Fatal I/O, encoding, structural and resource failures raise CsvInputError.
    Individually invalid/unsupported rows become issues instead of values.
    """
    profile = CsvProfile(profile)
    limits = limits or ParseLimits()
    raw = _read_regular_file(Path(path), limits.max_bytes)
    if len(raw) > limits.max_bytes:
        raise CsvInputError("Input exceeds the configured byte limit.")
    try:
        source_text = raw.decode("utf-8-sig")
    except UnicodeError as exc:
        raise CsvInputError("Input is not valid UTF-8.") from exc
    delimiter = ";" if profile == CsvProfile.DECIMAL_COMMA else ","
    _validate_quoting(source_text, delimiter)
    reader = csv.reader(io.StringIO(source_text, newline=""), delimiter=delimiter, strict=True)
    records: list[Observation] = []
    issues: list[InputIssue] = []
    input_count = 0
    try:
        header = next(reader, None)
        if header is None or len(header) != len(FIELDS) or set(header) != FIELDS:
            raise CsvInputError("CSV header must contain exactly record_id, type, observed_at, value, unit.")
        if any(len(value) > limits.max_field_chars for value in header):
            raise CsvInputError("CSV header exceeds the configured field limit.")
        while True:
            row = reader.line_num + 1
            entry = next(reader, None)
            if entry is None:
                break
            input_count += 1
            if input_count > limits.max_rows:
                raise CsvInputError("Input exceeds the configured row limit.")
            if any(len(value) > limits.max_field_chars for value in entry):
                raise CsvInputError("Input exceeds the configured field limit.")
            if len(entry) != len(header):
                issues.append(InputIssue(row, "column_count"))
                continue
            observation = _parse_observation(dict(zip(header, entry, strict=True)), profile, row)
            if isinstance(observation, InputIssue):
                issues.append(observation)
            else:
                records.append(observation)
    except csv.Error as exc:
        raise CsvInputError("CSV contains malformed quoting or an oversized field.") from exc
    return Dataset(hashlib.sha256(raw).hexdigest(), len(raw), profile, input_count, tuple(records), tuple(issues))
