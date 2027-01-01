"""Command line entry point."""
import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .csv_adapter import CsvInputError, parse_csv
from .apple_health import XmlInputError, parse_apple_health
from .models import AppleHealthProfile, CsvProfile, Dataset
from .reconcile import IdentityPolicy, reconcile
from .report import VerificationMode, build_receipt
from .verify import VerifyInputError, verify_receipt
from .workspace import PROFILE_CHOICES, WorkspaceInputError, build_workspace, export_receipt


def _load(path: Path, profile: str) -> Dataset:
    if profile == AppleHealthProfile.XML.value:
        return parse_apple_health(path)
    return parse_csv(path, CsvProfile(profile))


def main(argv: Sequence[str] | None = None) -> int:
    argv = list(argv) if argv is not None else sys.argv[1:]
    if argv and argv[0] == "verify":
        return _verify(argv[1:])
    if argv and argv[0] == "workspace":
        return _workspace(argv[1:])
    parser = argparse.ArgumentParser(prog="opencontinuity", description="Audit a local, read-only CSV or Apple Health XML migration.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    audit_parser = commands.add_parser("audit", help="Compare two explicit input artifacts")
    audit_parser.add_argument("source", type=Path)
    audit_parser.add_argument("target", type=Path)
    audit_parser.add_argument("--source-profile", required=True, choices=[profile.value for profile in CsvProfile] + [AppleHealthProfile.XML.value])
    audit_parser.add_argument("--target-profile", required=True, choices=[profile.value for profile in CsvProfile] + [AppleHealthProfile.XML.value])
    audit_parser.add_argument("--mode", required=True, choices=[mode.value for mode in VerificationMode])
    audit_parser.add_argument("--match-by", default=IdentityPolicy.EXPLICIT_ID.value, choices=[policy.value for policy in IdentityPolicy])
    audit_parser.add_argument("--include-values", action="store_true", help="Include sensitive record IDs, values and timestamps in the report.")
    verify_parser = commands.add_parser("verify", help="Recheck a receipt against caller-supplied files")
    verify_parser.add_argument("receipt", type=Path)
    verify_parser.add_argument("source", type=Path)
    verify_parser.add_argument("target", type=Path)
    verify_parser.add_argument("--include-values", action="store_true", help="Include sensitive record IDs, values and timestamps in the regenerated report.")
    workspace_parser = commands.add_parser("workspace", help="Headless run of the graphical audit workspace engine")
    workspace_parser.add_argument("source", type=Path)
    workspace_parser.add_argument("target", type=Path)
    workspace_parser.add_argument("--source-profile", required=True, choices=list(PROFILE_CHOICES))
    workspace_parser.add_argument("--target-profile", required=True, choices=list(PROFILE_CHOICES))
    workspace_parser.add_argument("--mode", required=True, choices=[mode.value for mode in VerificationMode])
    workspace_parser.add_argument("--match-by", default=IdentityPolicy.EXPLICIT_ID.value, choices=[policy.value for policy in IdentityPolicy])
    workspace_parser.add_argument("--include-values", action="store_true")
    workspace_parser.add_argument("--export-receipt", type=Path, help="Write the minimized JSON receipt to this path.")
    args = parser.parse_args(argv)
    if AppleHealthProfile.XML.value in (args.source_profile, args.target_profile) and args.match_by != IdentityPolicy.POINT_TIME.value:
        parser.error("Apple Health XML requires --match-by point-time (candidate matching).")
    try:
        source = _load(args.source, args.source_profile)
    except (CsvInputError, XmlInputError) as exc:
        print(f"source: {exc}", file=sys.stderr)
        return 2
    try:
        target = _load(args.target, args.target_profile)
    except (CsvInputError, XmlInputError) as exc:
        print(f"target: {exc}", file=sys.stderr)
        return 2
    audit = reconcile(source, target, identity_policy=IdentityPolicy(args.match_by))
    receipt = build_receipt(audit, VerificationMode(args.mode), include_values=args.include_values)
    print(json.dumps(receipt, ensure_ascii=True, sort_keys=True, indent=2))
    return 0 if audit.passed else 1


def _workspace(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="opencontinuity workspace", description="Run the audit engine used by the graphical workspace.")
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--source-profile", required=True, choices=list(PROFILE_CHOICES))
    parser.add_argument("--target-profile", required=True, choices=list(PROFILE_CHOICES))
    parser.add_argument("--mode", required=True, choices=[mode.value for mode in VerificationMode])
    parser.add_argument("--match-by", default=IdentityPolicy.EXPLICIT_ID.value, choices=[policy.value for policy in IdentityPolicy])
    parser.add_argument("--include-values", action="store_true")
    parser.add_argument("--export-receipt", type=Path, help="Write the minimized JSON receipt to this path.")
    args = parser.parse_args(argv)
    try:
        report = build_workspace(args.source, args.target, source_profile=args.source_profile,
                                 target_profile=args.target_profile, mode=args.mode,
                                 match_by=args.match_by, include_values=args.include_values)
    except WorkspaceInputError as exc:
        print(f"workspace: {exc}", file=sys.stderr)
        return 2
    if args.export_receipt is not None:
        try:
            export_receipt(report, args.export_receipt)
        except OSError as exc:
            print(f"workspace: receipt not writable: {exc}", file=sys.stderr)
            return 2
    summary = {"passed": report.passed, "coverage": report.coverage,
               "findings": report.counts, "source_accounted": report.source_accounted,
               "target_accounted": report.target_accounted,
               "identity_policy": report.identity_policy, "verification_mode": report.verification_mode,
               "finding_count": len(report.findings)}
    print(json.dumps(summary, ensure_ascii=True, sort_keys=True, indent=2))
    return 0 if report.passed else 1


def _verify(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="opencontinuity verify", description="Recheck a receipt against caller-supplied input files.")
    parser.add_argument("receipt", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--include-values", action="store_true", help="Include sensitive record IDs, values and timestamps in the regenerated report.")
    args = parser.parse_args(argv)
    try:
        result = verify_receipt(args.receipt, args.source, args.target, include_values=args.include_values)
    except VerifyInputError as exc:
        print(f"verify: {exc}", file=sys.stderr)
        return 2
    report = {"verification": "receipt-recheck", "software_version": __version__,
              "receipt": str(args.receipt), "passed": result.passed,
              "recomputed_passed": result.audit.passed,
              "summary": result.regenerated["summary"], "mismatches": list(result.mismatches)}
    print(json.dumps(report, ensure_ascii=True, sort_keys=True, indent=2))
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
