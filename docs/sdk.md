# SDK guide

`opencontinuity` exposes a stable public API (tracked by semver from v0.2.0) for integrating independent migration verification into other applications. The SDK, the CLI and the graphical workspace all share one engine: anything the GUI shows, the SDK returns.

```python
from opencontinuity import parse_csv, parse_apple_health, reconcile, build_receipt
```

## Design rules

- **Local and read-only.** No network access, no telemetry, no writes to input artifacts. Only receipt export and explicit user actions touch the filesystem.
- **Fail closed.** Adapter, engine and receipt failures raise typed exceptions or return reported findings; nothing silently truncates or guesses.
- **Values are private by default.** Record IDs, values and timestamps appear in receipts and reports only with `include_values=True`.
- **Deterministic.** Identical inputs and settings produce identical receipts.

## Profiles and policies

| Concept | Values | Meaning |
|---|---|---|
| Profile | `decimal_comma`, `decimal_point` | Declared CSV locale (semicolon/decimal-comma vs comma/decimal-dot). |
| Profile | `apple_health_xml` | Experimental direct Apple Health `export.xml` ingestion. |
| Identity policy | `explicit-id` (default) | Pair records by declared stable record IDs. |
| Identity policy | `point-time` | Bounded candidate match for scalar observations; required for Apple Health XML. |
| Verification mode | `preflight`, `supplied-destination` | Declared scope of the comparison. |

## Adapters

```python
from pathlib import Path
import opencontinuity as oc

source = oc.parse_csv(Path("source.csv"), oc.CsvProfile.DECIMAL_COMMA,
                      limits=oc.ParseLimits(max_bytes=8 * 1024 * 1024))
target = oc.load_dataset(Path("export.xml"), "apple_health_xml")  # dispatch by profile name
```

`Dataset` carries the input digest, recognized records and structured invalid/unsupported findings. `parse_csv` accepts `ParseLimits`; `parse_apple_health` accepts `limits` and `max_elements`. Fatal failures raise `CsvInputError` / `XmlInputError`; unsupported records are reported inside the dataset, not raised.

## Engine

```python
audit = oc.reconcile(source, target, identity_policy=oc.IdentityPolicy.EXPLICIT_ID)

audit.passed            # bool: no unresolved differences within declared scope
audit.coverage          # "complete-for-declared-scope" | "partial"
audit.counts            # {"equivalent": 1, "modified": 1, ...}
audit.source_accounted  # every source record explained by some finding
audit.target_accounted
audit.findings          # tuple[Finding, ...] with outcome, record_id,
                        # source/target observations, changed_fields, issues
```

Outcomes: `identical`, `equivalent`, `modified`, `missing`, `unexpected`, `duplicate`, `invalid`, `unsupported`. A declared unit conversion that yields an equal canonical value is `equivalent`; an undeclared unit change at equal canonical value is `modified`.

## Receipts

```python
receipt = oc.build_receipt(audit, oc.VerificationMode.PREFLIGHT)          # minimized
receipt = oc.build_receipt(audit, oc.VerificationMode.PREFLIGHT,
                           include_values=True)                           # private review
```

The receipt is a plain JSON-serializable dict: artifact digests and sizes, adapter and policy versions, coverage, counts, findings with row references and (optionally) record values. Receipts are at most 8 MiB when written; provenance is declared, not authenticated.

## Verification

```python
result = oc.verify_receipt(Path("receipt.json"), Path("source.csv"), Path("target.csv"))

result.passed      # receipt matches the supplied files
result.mismatches  # tuple of declared mismatch descriptions
```

`verify_receipt` rechecks digest, size, adapter/policy versions and reruns reconciliation against the stored receipt. Fatal receipt problems raise `VerifyInputError`; mismatches are reported, not guessed.

## Workspace (presentation layer)

```python
report = oc.build_workspace(Path("source.csv"), Path("target.csv"),
                            source_profile="decimal_comma",
                            target_profile="decimal_point",
                            mode="preflight",
                            match_by="explicit-id",
                            include_values=False)

report.passed, report.coverage, report.counts   # engine summary
report.findings                                 # WorkspaceFinding: outcome, record_id,
                                                # source_rows, target_rows, changed_fields,
                                                # issue_code, source_side, records
oc.export_receipt(report, Path("receipt.json"))  # same minimized JSON as the CLI
```

`build_workspace` is the exact entry point the CLI `workspace` subcommand and the Tkinter GUI use; `WorkspaceInputError` signals fatal input (including Apple Health XML without the `point-time` policy).

## Exceptions

| Exception | Raised by |
|---|---|
| `CsvInputError` | `parse_csv` fatal input/structure/limit failure |
| `XmlInputError` | `parse_apple_health` fatal failure |
| `WorkspaceInputError` | `build_workspace` fatal input or policy guard |
| `VerifyInputError` | `verify_receipt` unreadable/oversized/malformed receipt |

## Compatibility

Python 3.12+, standard library only. The GUI additionally requires Tkinter (`python-tk`); the SDK does not.