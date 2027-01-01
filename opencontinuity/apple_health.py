"""Bounded, read-only adapter for discrete point observations in Apple Health XML."""
import hashlib
import re
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from xml.parsers import expat

from .csv_adapter import CsvInputError, _parse_observation, _read_regular_file
from .models import AppleHealthProfile, CsvProfile, Dataset, InputIssue, Observation, ParseLimits

TYPES = {
    "HKQuantityTypeIdentifierBodyMass": "body_mass",
    "HKQuantityTypeIdentifierBodyFatPercentage": "body_fat_percentage",
}
APPLE_TIMESTAMP = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,6})? [+-](?:[01][0-9]|2[0-3])[0-5][0-9]"
)
XML_LIMITS = ParseLimits(max_bytes=64 * 1024 * 1024, max_rows=500_000)


class XmlInputError(ValueError):
    """Fatal XML input, structure or resource failure."""


def _normalize_timestamp(raw: str) -> datetime:
    if not APPLE_TIMESTAMP.fullmatch(raw) or raw.endswith("-0000"):
        raise ValueError("invalid Apple Health timestamp")
    date_time, offset = raw.rsplit(" ", 1)
    return datetime.fromisoformat(date_time.replace(" ", "T") + offset[:3] + ":" + offset[3:]).astimezone(timezone.utc)


def _point(attributes: dict[str, str], ordinal: int) -> Observation | InputIssue:
    mapped = TYPES.get(attributes.get("type", ""))
    if mapped is None:
        return InputIssue(ordinal, "unsupported_type", "unsupported")
    raw_start = attributes.get("startDate", "")
    try:
        start = _normalize_timestamp(raw_start)
        end = _normalize_timestamp(attributes.get("endDate", ""))
    except (ValueError, OverflowError):
        return InputIssue(ordinal, "invalid_timestamp")
    if start != end:
        return InputIssue(ordinal, "unsupported_interval", "unsupported")
    observation = _parse_observation({
        "record_id": f"xml-record-{ordinal}",
        "type": mapped,
        "observed_at": start.isoformat(),
        "value": attributes.get("value", ""),
        "unit": attributes.get("unit", ""),
    }, CsvProfile.DECIMAL_POINT, ordinal)
    if isinstance(observation, Observation):
        return replace(observation, raw_timestamp=raw_start)
    return observation


def parse_apple_health(path: Path, *, limits: ParseLimits | None = None, max_elements: int = 1_000_000) -> Dataset:
    """Read supported top-level XML observations; reject entity/external DTD input.

    Normal internal element and attribute declarations are accepted because
    Apple's exports may include them. DTD-supplied default attributes are not
    treated as record data. Top-level non-observation objects are counted as
    unsupported except ExportDate and Me, which are excluded metadata.
    """
    limits = limits or XML_LIMITS
    if type(max_elements) is not int or not 1 <= max_elements <= 1_000_000:
        raise ValueError("XML element limit must be between 1 and 1,000,000.")
    try:
        raw = _read_regular_file(Path(path), limits.max_bytes)
    except CsvInputError as exc:
        raise XmlInputError(str(exc)) from exc
    if len(raw) > limits.max_bytes:
        raise XmlInputError("Input exceeds the configured byte limit.")
    if b"\x00" in raw:
        raise XmlInputError("Input is not valid UTF-8 XML.")
    try:
        raw.decode("utf-8-sig")
    except UnicodeError as exc:
        raise XmlInputError("Input is not valid UTF-8.") from exc
    parser = expat.ParserCreate(encoding="UTF-8", namespace_separator="|")
    parser.specified_attributes = True
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    depth = elements = count = 0
    branch = ""
    records: list[Observation] = []
    issues: list[InputIssue] = []

    def deny(*_args: object) -> None:
        raise XmlInputError("XML entity declarations, external DTDs and entity references are not allowed.")

    def doctype(name: str, system: str | None, public: str | None, _internal: int) -> None:
        if name != "HealthData" or system is not None or public is not None:
            deny()

    def declaration(_version: str, encoding: str | None, _standalone: int) -> None:
        if encoding and encoding.upper() not in ("UTF-8", "UTF8"):
            raise XmlInputError("Only UTF-8 XML is supported.")

    def attribute_declaration(element: str, attribute: str, kind: str,
                              _default: str | None, _required: int) -> None:
        # Non-CDATA DTD attributes can normalize whitespace before validation.
        if element == "Record" and attribute in {"type", "unit", "value", "startDate", "endDate"} and kind != "CDATA":
            raise XmlInputError("DTD must not redefine measurement attributes as non-CDATA types.")

    def start_element(name: str, attrs: dict[str, str]) -> None:
        nonlocal depth, elements, count, branch
        depth += 1
        elements += 1
        if depth > 32 or elements > max_elements:
            raise XmlInputError("XML exceeds the configured nesting or element limit.")
        if len(attrs) > 128 or any(len(key) > limits.max_field_chars or len(value) > limits.max_field_chars
                                   for key, value in attrs.items()) or len(name) > limits.max_field_chars:
            raise XmlInputError("XML exceeds the configured attribute or field limit.")
        if depth == 1:
            if name != "HealthData":
                raise XmlInputError("XML root must be HealthData.")
            return
        if depth > 2:
            if branch == "descriptor" or (branch == "point" and (depth != 3 or name != "MetadataEntry")):
                raise XmlInputError("Unexpected nested element in a supported measurement or export descriptor.")
            return
        if name in ("ExportDate", "Me"):
            branch = "descriptor"
            return
        count += 1
        if count > limits.max_rows:
            raise XmlInputError("XML exceeds the configured record limit.")
        result = _point(attrs, count) if name == "Record" else InputIssue(count, "unsupported_element", "unsupported")
        if isinstance(result, Observation):
            records.append(result)
            branch = "point"
        else:
            issues.append(result)
            branch = "unsupported"

    def text_content(data: str) -> None:
        if data.strip() and (depth <= 1 or branch in ("point", "descriptor")):
            raise XmlInputError("Unexpected text in a supported measurement or export descriptor.")

    def end_element(_name: str) -> None:
        nonlocal depth, branch
        if depth == 2:
            branch = ""
        depth -= 1

    parser.StartDoctypeDeclHandler = doctype
    parser.XmlDeclHandler = declaration
    parser.EntityDeclHandler = deny
    parser.ExternalEntityRefHandler = deny
    parser.SkippedEntityHandler = deny
    parser.UnparsedEntityDeclHandler = deny
    parser.NotationDeclHandler = deny
    parser.AttlistDeclHandler = attribute_declaration
    parser.CharacterDataHandler = text_content
    parser.StartElementHandler = start_element
    parser.EndElementHandler = end_element
    try:
        for offset in range(0, len(raw), 64 * 1024):
            parser.Parse(raw[offset:offset + 64 * 1024], False)
        parser.Parse(b"", True)
    except expat.ExpatError as exc:
        raise XmlInputError("XML is malformed or contains a prohibited reference.") from exc
    return Dataset(hashlib.sha256(raw).hexdigest(), len(raw), AppleHealthProfile.XML, count, tuple(records), tuple(issues))
