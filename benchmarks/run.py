"""Migration benchmark suite for OpenContinuity.

Runs every dataset under ``benchmarks/datasets`` through the same audited
engine as the CLI and GUI, compares the outcome per record against the
dataset manifest, and reports recall and false-positive rates for
known-change detection. Pure standard library; synthetic data only.

Usage::

    python3 -m benchmarks.run                 # all datasets, text report
    python3 -m benchmarks.run --json          # machine-readable summary
    python3 -m benchmarks.run --dataset b01-locale-precision
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from opencontinuity.models import AppleHealthProfile, CsvProfile
from opencontinuity.reconcile import IdentityPolicy
from opencontinuity.report import VerificationMode
from opencontinuity.workspace import PROFILE_CHOICES, build_workspace

ROOT = Path(__file__).resolve().parent
DATASETS = ROOT / "datasets"


@dataclass(frozen=True, slots=True)
class ExpectedFinding:
    record_id: str
    outcome: str


@dataclass(frozen=True, slots=True)
class DatasetManifest:
    name: str
    source_profile: str
    target_profile: str
    match_by: str
    mode: str
    expected_unconditional_pass: bool
    findings: tuple[ExpectedFinding, ...]
    notes: str


@dataclass(frozen=True, slots=True)
class DatasetResult:
    manifest: DatasetManifest
    passed: bool
    coverage: str
    counts: dict[str, int]
    actual: dict[str, str]          # record_id -> outcome
    matched: set[str]
    missed: set[str]                # expected but absent from actual
    false_positives: set[str]       # actual ids not in expected
    wrong_outcome: set[str]         # id present in both but outcome differs
    unexpected_findings: int        # findings without record ids (issue-level)


def _read_manifest(path: Path) -> DatasetManifest:
    data = json.loads(path.read_text())
    name = path.parent.name
    findings = tuple(
        ExpectedFinding(record_id=item["record_id"], outcome=item["outcome"])
        for item in data.get("findings", [])
    )
    return DatasetManifest(
        name=name,
        source_profile=data["source_profile"],
        target_profile=data["target_profile"],
        match_by=data.get("match_by", IdentityPolicy.EXPLICIT_ID.value),
        mode=data.get("mode", VerificationMode.PREFLIGHT.value),
        expected_unconditional_pass=bool(data.get("expected_unconditional_pass", False)),
        findings=findings,
        notes=data.get("notes", ""),
    )


def run_dataset(manifest: DatasetManifest) -> DatasetResult:
    base = DATASETS / manifest.name
    report = build_workspace(base / "source.csv" if (base / "source.csv").exists()
                             else base / "source.xml",
                             base / "target.csv" if (base / "target.csv").exists()
                             else base / "target.xml",
                             source_profile=manifest.source_profile,
                             target_profile=manifest.target_profile,
                             mode=manifest.mode,
                             match_by=manifest.match_by,
                             include_values=True)
    actual: dict[str, str] = {}
    unexpected = 0
    for finding in report.findings:
        if finding.record_id is None:
            unexpected += 1
            continue
        # A record may appear in more than one finding (e.g. duplicate);
        # keep the first and worst-known outcome for comparison.
        if finding.record_id not in actual:
            actual[finding.record_id] = finding.outcome
    expected = {item.record_id: item.outcome for item in manifest.findings}
    matched = {rid for rid in expected if rid in actual and expected[rid] == actual[rid]}
    missed = set(expected) - set(actual)
    wrong_outcome = {rid for rid in expected if rid in actual and expected[rid] != actual[rid]}
    false_positives = set(actual) - set(expected)
    return DatasetResult(
        manifest=manifest,
        passed=report.passed,
        coverage=report.coverage,
        counts=report.counts,
        actual=actual,
        matched=matched,
        missed=missed,
        false_positives=false_positives,
        wrong_outcome=wrong_outcome,
        unexpected_findings=unexpected,
    )


def _rates(results: list[DatasetResult]) -> tuple[float, float]:
    """Recall and false-positive rate across all expected findings."""
    total_expected = sum(len(r.manifest.findings) for r in results)
    if not total_expected:
        return 1.0, 0.0
    detected = sum(len(r.matched) for r in results)
    recall = detected / total_expected
    total_actual = sum(len(r.actual) for r in results)
    fp = sum(len(r.false_positives) + len(r.wrong_outcome) for r in results)
    fp_rate = fp / total_actual if total_actual else 0.0
    return recall, fp_rate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="benchmarks.run", description="OpenContinuity migration benchmark suite")
    parser.add_argument("--dataset", help="Run a single dataset by directory name")
    parser.add_argument("--json", action="store_true", help="Emit a machine-readable summary")
    args = parser.parse_args(argv)

    manifests = []
    for path in sorted(DATASETS.glob("*/manifest.json")):
        manifest = _read_manifest(path)
        if args.dataset and manifest.name != args.dataset:
            continue
        manifests.append(manifest)
    if not manifests:
        print(f"no datasets found under {DATASETS}" + (f" matching {args.dataset}" if args.dataset else ""),
              file=sys.stderr)
        return 2

    results = [run_dataset(manifest) for manifest in manifests]
    recall, fp_rate = _rates(results)
    failed = [r for r in results if r.missed or r.false_positives or r.wrong_outcome]

    if args.json:
        payload = {
            "suite": "opencontinuity-migration-benchmark",
            "dataset_count": len(results),
            "datasets": [{
                "name": r.manifest.name,
                "passed": r.passed,
                "coverage": r.coverage,
                "counts": r.counts,
                "expected": {i.record_id: i.outcome for i in r.manifest.findings},
                "actual": r.actual,
                "matched": sorted(r.matched),
                "missed": sorted(r.missed),
                "false_positives": sorted(r.false_positives),
                "wrong_outcome": sorted(r.wrong_outcome),
                "unexpected_findings": r.unexpected_findings,
            } for r in results],
            "recall": round(recall, 4),
            "false_positive_rate": round(fp_rate, 4),
        }
        print(json.dumps(payload, ensure_ascii=True, sort_keys=True, indent=2))
        return 1 if failed else 0

    print(f"OpenContinuity migration benchmark — {len(results)} dataset(s)\n")
    for r in results:
        mark = "ok " if not (r.missed or r.false_positives or r.wrong_outcome) else "!! "
        print(f"  {mark}{r.manifest.name}: pass={r.passed} coverage={r.coverage} "
              f"counts={r.counts} matched={len(r.matched)}/{len(r.manifest.findings)}")
        if r.missed:
            print(f"      missed: {', '.join(sorted(r.missed))}")
        if r.wrong_outcome:
            print(f"      wrong outcome: {', '.join(sorted(r.wrong_outcome))}")
        if r.false_positives:
            print(f"      false positives: {', '.join(sorted(r.false_positives))}")
    print(f"\nrecall: {recall:.2%}   false-positive rate: {fp_rate:.2%}   "
          f"datasets failing: {len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())