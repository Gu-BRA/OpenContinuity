"""Privacy-conscious, deterministic audit receipts."""
from enum import StrEnum
from typing import Any

from . import __version__
from .csv_adapter import UNIT_FACTORS
from .models import AppleHealthProfile, Dataset, Observation
from .reconcile import AuditResult, Finding, IdentityPolicy


class VerificationMode(StrEnum):
    PREFLIGHT = "preflight"
    SUPPLIED_DESTINATION = "supplied-destination"


def _artifact(dataset: Dataset) -> dict[str, Any]:
    xml = dataset.profile == AppleHealthProfile.XML
    units = {kind: {unit: str(factor) for unit, factor in equivalences.items()}
             for kind, equivalences in UNIT_FACTORS.items()} if not xml else {}
    return {"sha256": dataset.input_sha256, "size_bytes": dataset.size_bytes,
            "adapter": "apple-health-xml" if xml else "csv", "adapter_version": "0.1",
            "profile": dataset.profile.value, "locator_kind": "top-level-record-ordinal" if xml else "physical-row",
            "record_count": dataset.input_count,
            **({"unit_equivalences": units} if units else {})}


def _private_record(observation: Observation) -> dict[str, Any]:
    result = {"row": observation.row, "type": observation.record_type,
              "timestamp_utc": observation.observed_at.isoformat(),
              "raw_timestamp": observation.raw_timestamp, "value": format(observation.value, "f"),
              "raw_value": observation.raw_value, "unit": observation.unit}
    if observation.unit_converted:
        result["unit_converted"] = True
    return result


def _finding(item: Finding, include_values: bool) -> dict[str, Any]:
    result: dict[str, Any] = {
        "outcome": item.outcome,
        "source_rows": [record.row for record in item.source],
        "target_rows": [record.row for record in item.target],
    }
    if item.changed_fields:
        result["changed_fields"] = list(item.changed_fields)
    if item.source_issue is not None:
        result["source_rows"].append(item.source_issue.row)
        result["issue_code"] = item.source_issue.code
    if item.target_issue is not None:
        result["target_rows"].append(item.target_issue.row)
        result["issue_code"] = item.target_issue.code
    if include_values and item.record_id is not None:
        result["record_id"] = item.record_id
        result["source_records"] = [_private_record(record) for record in item.source]
        result["target_records"] = [_private_record(record) for record in item.target]
    return result


def build_receipt(audit: AuditResult, mode: VerificationMode, *, include_values: bool = False) -> dict[str, Any]:
    """Emit an audit report without raw record values or identifiers by default."""
    mode = VerificationMode(mode)
    limitations = [
        "A pass only concerns supported records in the two supplied files under the declared exact policy.",
        "File hashes identify bytes; they do not establish authenticity, completeness or clinical accuracy.",
        "Record counts, row locations and file digests may still reveal information; review before sharing.",
        "Supported units: body mass in kg with exact declared lb equivalence (factor 2.2046226218, canonical kg), and body fat percentage in %. Converted values are exact Decimal arithmetic; undeclared units remain unsupported.",
    ]
    if audit.identity_policy == IdentityPolicy.POINT_TIME:
        limitations.append("Type and normalized point time identify candidates, not guaranteed shared record identities; collisions remain unresolved.")
    if AppleHealthProfile.XML in (audit.source.profile, audit.target.profile):
        limitations.append("Apple Health XML compares supported scalar point measurements only, not source/device metadata, creation dates, embedded metadata or profile/export descriptors. Other top-level objects are reported as unsupported.")
    if mode == VerificationMode.PREFLIGHT:
        limitations.append("A preflight comparison is not independent evidence that a destination service stored the data.")
    else:
        limitations.append("The destination file is caller-supplied; its independent provenance is not authenticated.")
    if include_values:
        limitations.append("This report includes raw personal record identifiers, timestamps and values. Keep it private.")
    return {
        "receipt_version": "0.1",
        "software_version": __version__,
        "policy_id": "point-time-exact-decimal-v1" if audit.identity_policy == IdentityPolicy.POINT_TIME else "explicit-id-exact-decimal-aware-time-v1",
        "identity_policy": audit.identity_policy.value,
        "verification_mode": mode.value,
        "passed": audit.passed,
        "coverage": audit.coverage,
        "includes_record_values": include_values,
        "artifacts": {"source": _artifact(audit.source), "target": _artifact(audit.target)},
        "summary": {"findings": audit.counts, "source_accounted": audit.source_accounted,
                    "target_accounted": audit.target_accounted},
        "findings": [_finding(item, include_values) for item in audit.findings],
        "limitations": limitations,
    }
