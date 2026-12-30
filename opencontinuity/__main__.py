"""Command line entry point."""
import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from . import __version__
from .csv_adapter import CsvInputError, parse_csv
from .models import CsvProfile
from .reconcile import reconcile
from .report import VerificationMode, build_receipt


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="opencontinuity", description="Audit a local, read-only CSV migration.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    audit_parser = commands.add_parser("audit", help="Compare two explicit CSV artifacts")
    audit_parser.add_argument("source", type=Path)
    audit_parser.add_argument("target", type=Path)
    audit_parser.add_argument("--source-profile", required=True, choices=[profile.value for profile in CsvProfile])
    audit_parser.add_argument("--target-profile", required=True, choices=[profile.value for profile in CsvProfile])
    audit_parser.add_argument("--mode", required=True, choices=[mode.value for mode in VerificationMode])
    audit_parser.add_argument("--include-values", action="store_true", help="Include sensitive record IDs, values and timestamps in the report.")
    args = parser.parse_args(argv)
    try:
        source = parse_csv(args.source, CsvProfile(args.source_profile))
    except CsvInputError as exc:
        print(f"source: {exc}", file=sys.stderr)
        return 2
    try:
        target = parse_csv(args.target, CsvProfile(args.target_profile))
    except CsvInputError as exc:
        print(f"target: {exc}", file=sys.stderr)
        return 2
    audit = reconcile(source, target)
    receipt = build_receipt(audit, VerificationMode(args.mode), include_values=args.include_values)
    print(json.dumps(receipt, ensure_ascii=True, sort_keys=True, indent=2))
    return 0 if audit.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
