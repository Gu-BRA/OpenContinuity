# First prototype implementation plan

**Goal:** deliver an independently testable, read-only CSV migration audit on explicitly mapped synthetic health exports.

**Architecture:** a strict ingestion layer parses source and target data into canonical observations; a deterministic comparator reconciles records by stable IDs; a CLI emits a portable, JSON-formatted audit result. Both the CLI and eventual GUI will use the same core API.

**Technology:** Python 3.12+, standard library in the initial prototype, `unittest` for behavior tests, GitHub Actions for CI.

**Design:** [Technical design](design.md). This first slice is intentionally narrower than the full six-month roadmap.

## Constraints

- Local and read-only; no network, third-party account access, direct Apple Health write-back, private input telemetry, or real health data in the repository.
- Only two declared CSV formats initially: semicolon-delimited decimal-comma and comma-delimited decimal-dot.
- Explicit stable record IDs only. No unverifiable identity matching or implicit locale/timezone.
- Decimal quantities and timezone-aware timestamps; distinguish missing values from zero.
- Unsupported types, duplicate IDs, malformed rows, missing or extra records and ambiguous input cannot yield an unconditional pass.
- Do not claim independent verification of a third-party service when comparing a generated preflight file.

## Task 1 — Data ingestion and validated synthetic fixtures

Files: `opencontinuity/models.py`, `opencontinuity/csv_adapter.py`, `tests/test_csv_adapter.py`.

Interfaces:
- `parse_csv(path: Path, profile: CsvProfile) -> Dataset`.
- `CsvProfile`: `decimal_comma` or `decimal_point`.
- `Dataset`: input digest, recognized records and structured invalid/unsupported findings.
- Parsed observation: stable ID, supported type, aware UTC timestamp, decimal value, unit and row locator.

Test-driven acceptance:
- [x] Parse the public source fixture and confirm `Decimal("72.4")`, the original unit `kg` and normalized UTC timestamp.
- [x] Parse target fixture and confirm the changed value is exactly zero; reject a blank numerical field separately.
- [x] Reject malformed separators, absent/duplicate headers, missing identity or timezone, NaN/Infinity, unsupported units/types, oversized records and files. Account for all invalid or unsupported records.
- [x] Confirm repeated record IDs are reported without silently overwriting.
- [x] Run the ingestion test suite and commit only after the expected red/green cycle.

Initial safety limits should be explicit and configurable within tested bounds; report an exceeded limit and fail, never silently truncate. Test format and resource constraints with synthetic data.

## Task 2 — Deterministic reconciliation

Files: `opencontinuity/reconcile.py`, `tests/test_reconcile.py`.

Interfaces: `reconcile(source: Dataset, target: Dataset) -> AuditResult`. Outcome labels: identical, equivalent, modified, missing, unexpected, duplicate/ambiguous, invalid/unsupported. Any unsupported transform remains unresolved.

Test-driven acceptance:
- [x] Reconcile the repository demonstration: mass-001 modified, mass-002 equivalent, mass-003 missing, mass-004 unexpected.
- [x] Account for every source and target record, including rejected and duplicate groups.
- [x] Identical values expressed with differing explicit offsets reconcile to the same instant.
- [x] Changed time, type, unit or value is never an unconditional pass. Explicit unit conversion is a later milestone.
- [x] Matching does not depend on input order; duplicates cannot be arbitrarily paired.
- [x] Run full tests and commit after implementation passes.

## Task 3 — CLI, receipt and CI

Files: `opencontinuity/__main__.py`, `opencontinuity/report.py`, `tests/test_cli.py`, `pyproject.toml`, `.github/workflows/tests.yml`, `README.md`.

Proposed command:

```sh
python -m opencontinuity audit examples/source.csv examples/target.csv \
  --source-profile decimal_comma --target-profile decimal_point --mode preflight
```

Exit 0: completed, declared scope reconciles without unresolved findings; exit 1: completed with discrepancies; exit 2: invalid arguments or execution/input failure.

Test-driven acceptance:
- [x] CLI demo returns exit 1 and machine-readable summary with the four expected outcomes.
- [x] Identical valid artifacts return exit 0 under the declared policy; receipts distinguish preflight and supplied destination modes.
- [x] Invalid path/schema/limit produces exit 2 and actionable error; never claims a pass.
- [x] Receipt contains SHA-256 digests and version identifiers; the same inputs and policy produce the same deterministic result.
- [x] Default report avoids unnecessary raw personal data; any value-inclusive output requires an explicit option.
- [ ] GitHub Actions run verified after publication. Local Python 3.12 unit tests and demo were exercised from the repository root; actual capabilities and limitations are documented.

## Prototype release gate

Only mark an initial release ready after the CLI works on the public synthetic fixture, tests pass, privacy boundaries are verified, and capabilities are documented accurately. Apple Health XML, richer schemas, semantic unit equivalence and optional AI mapping are later tasks. They must not be represented as functioning integrations in the first prototype.
