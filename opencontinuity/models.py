"""Canonical data types for the initial CSV audit."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum


class AppleHealthProfile(StrEnum):
    XML = "apple_health_xml"


class CsvProfile(StrEnum):
    DECIMAL_COMMA = "decimal_comma"
    DECIMAL_POINT = "decimal_point"


@dataclass(frozen=True, slots=True)
class ParseLimits:
    max_bytes: int = 8 * 1024 * 1024
    max_rows: int = 100_000
    max_field_chars: int = 4_096

    def __post_init__(self) -> None:
        caps = ((self.max_bytes, 64 * 1024 * 1024),
                (self.max_rows, 1_000_000), (self.max_field_chars, 65_536))
        if any(type(value) is not int or not 1 <= value <= cap for value, cap in caps):
            raise ValueError("Parse limits must be positive integers within supported caps.")


@dataclass(frozen=True, slots=True)
class Observation:
    record_id: str
    record_type: str
    observed_at: datetime
    value: Decimal
    unit: str
    raw_timestamp: str
    raw_value: str
    row: int
    # True when the declared unit is not the canonical unit but an explicitly
    # accepted equivalent that normalizes onto the canonical unit exactly.
    unit_converted: bool = False


@dataclass(frozen=True, slots=True)
class InputIssue:
    row: int
    code: str
    classification: str = "invalid"


@dataclass(frozen=True, slots=True)
class Dataset:
    input_sha256: str
    size_bytes: int
    profile: CsvProfile | AppleHealthProfile
    input_count: int
    records: tuple[Observation, ...]
    issues: tuple[InputIssue, ...]

    @property
    def duplicate_ids(self) -> tuple[str, ...]:
        counts = Counter(record.record_id for record in self.records)
        return tuple(sorted(key for key, count in counts.items() if count > 1))
