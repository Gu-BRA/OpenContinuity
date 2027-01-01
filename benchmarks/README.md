# Migration benchmark suite

Reproducible, synthetic-only benchmark datasets with expected outcomes per record, run through the same audited engine as the CLI and GUI. The suite measures known-change detection: recall (expected findings the engine reports) and false-positive rate (reported findings the manifest does not expect).

## Run

```sh
python3 -m benchmarks.run            # text report, exit 0 when all datasets match
python3 -m benchmarks.run --json     # machine-readable summary
python3 -m benchmarks.run --dataset b01-locale-precision
```

Exit codes: **0** every dataset matches its manifest; **1** at least one dataset has missed, wrongly-outcomed or unexpected findings; **2** usage error (e.g. unknown dataset name).

## Datasets

| Dataset | Scenario | Expected |
|---|---|---|
| `b01-locale-precision` | Decimal comma → dot with trailing-zero padding, one corrupted zero, one missing record, one unexpected extra. | 1 modified, 2 equivalent, 1 missing, 1 unexpected |
| `b02-unit-conversion` | Declared `lb → kg` conversion (factor 2.2046226218); target values are exact products truncated to 7 decimals, so converted rows compare as modified. | 2 modified, 1 equivalent |
| `b03-timestamp-offsets` | Same instants across different offsets (equivalent) vs one hour shifted at equal value (modified time). | 2 equivalent, 1 modified |
| `b04-clean-pass` | Identical canonical values across locale and offset differences. | Unconditional pass (3 equivalent) |

`b04-clean-pass` is the only expected unconditional pass in the suite.

## Manifest format

Each dataset directory contains `source.csv`/`target.csv` (or `source.xml`/`target.xml` for `apple_health_xml` profiles) and a `manifest.json`:

```json
{
  "source_profile": "decimal_comma",
  "target_profile": "decimal_point",
  "match_by": "explicit-id",
  "mode": "preflight",
  "expected_unconditional_pass": false,
  "notes": "scenario description",
  "findings": [
    {"record_id": "b01-mass-001", "outcome": "modified"}
  ]
}
```

Findings with `record_id: null` (issue-level findings such as duplicates or invalid rows) are counted as `unexpected_findings` and must be zero in the current datasets; extend the manifest format when issue-level expectations are needed.

## Methodology notes

- Data classification: synthetic. No real health data appears in any dataset.
- The runner uses `build_workspace` with `include_values=True` only to read record IDs; values never leave the process.
- Rates are computed across all expected findings: recall = matched / expected; false-positive rate = (unexpected + wrong-outcome) / actual.
- A dataset passes when its manifest is satisfied exactly: no missed, no wrong outcome, no false positives, and the unconditional-pass flag matches the engine result.
- `tests/test_benchmarks.py` asserts the suite end-to-end, so a regression in the engine or a stale manifest fails CI.

## Adding a dataset

1. Create `benchmarks/datasets/<name>/` with source, target and `manifest.json`.
2. Run `python3 -m opencontinuity audit <source> <target> --source-profile … --target-profile … --mode preflight --include-values` and record the actual outcomes in the manifest.
3. `python3 -m benchmarks.run` must exit 0; add the dataset name to the table above and to `tests/test_benchmarks.py` if it changes the suite invariants.