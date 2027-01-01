"""Deterministic reconciliation by explicit shared record IDs."""
from collections import Counter, defaultdict
import hashlib
from enum import StrEnum
from dataclasses import dataclass

from .models import AppleHealthProfile, Dataset, InputIssue, Observation


class IdentityPolicy(StrEnum):
    EXPLICIT_ID = "explicit-id"
    POINT_TIME = "point-time"


@dataclass(frozen=True, slots=True)
class Finding:
    outcome: str
    record_id: str | None = None
    source: tuple[Observation, ...] = ()
    target: tuple[Observation, ...] = ()
    source_issue: InputIssue | None = None
    target_issue: InputIssue | None = None
    changed_fields: tuple[str, ...] = ()

    @property
    def source_count(self) -> int:
        return len(self.source) + int(self.source_issue is not None)

    @property
    def target_count(self) -> int:
        return len(self.target) + int(self.target_issue is not None)


@dataclass(frozen=True, slots=True)
class AuditResult:
    source: Dataset
    target: Dataset
    findings: tuple[Finding, ...]
    identity_policy: IdentityPolicy = IdentityPolicy.EXPLICIT_ID

    @property
    def counts(self) -> dict[str, int]:
        return dict(sorted(Counter(item.outcome for item in self.findings).items()))

    @property
    def source_accounted(self) -> int:
        return sum(item.source_count for item in self.findings)

    @property
    def target_accounted(self) -> int:
        return sum(item.target_count for item in self.findings)

    @property
    def coverage(self) -> str:
        partial = {"duplicate", "invalid", "unsupported", "empty_scope", "accounting_error"}
        return ("partial" if any(item.outcome in partial for item in self.findings)
                else "complete-for-declared-scope")

    @property
    def passed(self) -> bool:
        return (bool(self.findings) and self.coverage == "complete-for-declared-scope"
                and self.source_accounted == self.source.input_count
                and self.target_accounted == self.target.input_count
                and all(item.outcome in {"identical", "equivalent"} for item in self.findings))


def _groups(dataset: Dataset, identity_policy: IdentityPolicy) -> dict[str, tuple[Observation, ...]]:
    records: dict[str, list[Observation]] = defaultdict(list)
    for entry in dataset.records:
        if identity_policy == IdentityPolicy.POINT_TIME:
            # Value/unit and source labels are deliberately excluded. Equal keys
            # are candidates, not proof of identity; collisions remain unresolved.
            material = entry.record_type + "\0" + entry.observed_at.isoformat()
            key = "pt-v1:" + hashlib.sha256(material.encode("utf-8")).hexdigest()
        else:
            key = entry.record_id
        records[key].append(entry)
    return {key: tuple(sorted(entries, key=lambda entry: entry.row)) for key, entries in records.items()}


def _match(key: str, source: tuple[Observation, ...], target: tuple[Observation, ...]) -> Finding:
    if len(source) > 1 or len(target) > 1:
        return Finding("duplicate", key, source, target)
    if not source:
        return Finding("unexpected", key, source, target)
    if not target:
        return Finding("missing", key, source, target)
    left, right = source[0], target[0]
    changes = tuple(label for label, a, b in (
        ("type", left.record_type, right.record_type),
        ("timestamp", left.observed_at, right.observed_at),
        ("value", left.value, right.value),
    ) if a != b)
    if changes:
        return Finding("modified", key, source, target, changed_fields=changes)
    # Canonical values are equal; a differing unit label means one side holds
    # an explicitly declared conversion, which is equivalent, not identical.
    converted = left.unit != right.unit
    if converted and not (left.unit_converted or right.unit_converted):
        # Undeclared unit change at equal canonical value: still a change.
        return Finding("modified", key, source, target, changed_fields=("unit",))
    same_representation = (left.raw_timestamp == right.raw_timestamp and left.raw_value == right.raw_value
                           and left.unit == right.unit)
    return Finding("identical" if same_representation else "equivalent", key, source, target)


def reconcile(source: Dataset, target: Dataset, *, identity_policy: IdentityPolicy = IdentityPolicy.EXPLICIT_ID) -> AuditResult:
    """Compare validated records with a declared policy; collisions remain unresolved."""
    identity_policy = IdentityPolicy(identity_policy)
    if AppleHealthProfile.XML in (source.profile, target.profile) and identity_policy != IdentityPolicy.POINT_TIME:
        raise ValueError("Apple Health XML requires the explicit point-time candidate matching policy.")
    left, right = _groups(source, identity_policy), _groups(target, identity_policy)
    findings = [_match(key, left.get(key, ()), right.get(key, ())) for key in sorted(left.keys() | right.keys())]
    findings.extend(Finding(issue.classification, source_issue=issue)
                    for issue in sorted(source.issues, key=lambda item: (item.row, item.code)))
    findings.extend(Finding(issue.classification, target_issue=issue)
                    for issue in sorted(target.issues, key=lambda item: (item.row, item.code)))
    if not findings:
        findings.append(Finding("empty_scope"))
    audit = AuditResult(source, target, tuple(findings), identity_policy)
    if audit.source_accounted != source.input_count or audit.target_accounted != target.input_count:
        findings.append(Finding("accounting_error"))
        audit = AuditResult(source, target, tuple(findings), identity_policy)
    return audit
