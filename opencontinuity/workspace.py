"""Headless view model for the local graphical audit workspace.

Builds everything the GUI needs from the same audited engine as the CLI:
artifact digests, coverage, discrepancy groups with row/record references
and an exportable minimized JSON receipt. No network, no telemetry and no
input mutation; the GUI layer only presents this structure.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import __version__
from .apple_health import XmlInputError, parse_apple_health
from .csv_adapter import CsvInputError, parse_csv
from .models import AppleHealthProfile, CsvProfile, Dataset
from .reconcile import IdentityPolicy, reconcile
from .report import VerificationMode, build_receipt


class WorkspaceInputError(ValueError):
    """Fatal input, structure or resource failure while building the workspace."""


@dataclass(frozen=True, slots=True)
class WorkspaceFinding:
    outcome: str
    record_id: str | None
    source_rows: tuple[int, ...]
    target_rows: tuple[int, ...]
    changed_fields: tuple[str, ...]
    issue_code: str | None
    source_side: str | None   # "source", "target" or None for paired findings
    source_records: tuple[dict[str, Any], ...] = ()
    target_records: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True, slots=True)
class WorkspaceReport:
    passed: bool
    coverage: str
    counts: dict[str, int]
    source_accounted: int
    target_accounted: int
    identity_policy: str
    verification_mode: str
    includes_record_values: bool
    source_artifact: dict[str, Any]
    target_artifact: dict[str, Any]
    findings: tuple[WorkspaceFinding, ...]
    receipt: dict[str, Any]
    software_version: str


PROFILE_CHOICES = tuple(profile.value for profile in CsvProfile) + (AppleHealthProfile.XML.value,)


def load_dataset(path: Path, profile: str) -> Dataset:
    if profile == AppleHealthProfile.XML.value:
        return parse_apple_health(Path(path))
    return parse_csv(Path(path), CsvProfile(profile))


def build_workspace(source_path: Path, target_path: Path, *,
                    source_profile: str, target_profile: str,
                    mode: str = VerificationMode.PREFLIGHT.value,
                    match_by: str = IdentityPolicy.EXPLICIT_ID.value,
                    include_values: bool = False) -> WorkspaceReport:
    """Run the audited engine once and shape the result for presentation."""
    mode = VerificationMode(mode)
    policy = IdentityPolicy(match_by)
    if AppleHealthProfile.XML.value in (source_profile, target_profile) and policy != IdentityPolicy.POINT_TIME:
        raise WorkspaceInputError("Apple Health XML requires the point-time matching policy.")
    try:
        source = load_dataset(source_path, source_profile)
    except (CsvInputError, XmlInputError) as exc:
        raise WorkspaceInputError(f"source: {exc}") from exc
    try:
        target = load_dataset(target_path, target_profile)
    except (CsvInputError, XmlInputError) as exc:
        raise WorkspaceInputError(f"target: {exc}") from exc
    audit = reconcile(source, target, identity_policy=policy)
    receipt = build_receipt(audit, mode, include_values=include_values)

    from .report import _finding, _private_record  # noqa: PLC0415 - private shaping helper
    findings: list[WorkspaceFinding] = []
    for item in audit.findings:
        rendered = _finding(item, include_values)
        side = None
        if item.source_issue is not None and item.target_issue is None:
            side = "source"
        elif item.target_issue is not None and item.source_issue is None:
            side = "target"
        findings.append(WorkspaceFinding(
            outcome=item.outcome,
            record_id=item.record_id,
            source_rows=tuple(rendered["source_rows"]),
            target_rows=tuple(rendered["target_rows"]),
            changed_fields=tuple(rendered.get("changed_fields", ())),
            issue_code=rendered.get("issue_code"),
            source_side=side,
            source_records=tuple(rendered.get("source_records", ())),
            target_records=tuple(rendered.get("target_records", ())),
        ))
    return WorkspaceReport(
        passed=audit.passed,
        coverage=audit.coverage,
        counts=audit.counts,
        source_accounted=audit.source_accounted,
        target_accounted=audit.target_accounted,
        identity_policy=policy.value,
        verification_mode=mode.value,
        includes_record_values=include_values,
        source_artifact=receipt["artifacts"]["source"],
        target_artifact=receipt["artifacts"]["target"],
        findings=tuple(findings),
        receipt=receipt,
        software_version=__version__,
    )


def export_receipt(report: WorkspaceReport, path: Path) -> None:
    """Write the minimized receipt JSON; the caller chooses a fresh path."""
    import json
    Path(path).write_text(json.dumps(report.receipt, ensure_ascii=True, sort_keys=True, indent=2) + "\n")