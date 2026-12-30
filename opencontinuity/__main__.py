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


def _load(path: Path, profile: str) -> Dataset:
    if profile == AppleHealthProfile.XML.value:
        return parse_apple_health(path)
    return parse_csv(path, CsvProfile(profile))


def main(argv: Sequence[str] | None = None) -> int:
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


if __name__ == "__main__":
    raise SystemExit(main())
