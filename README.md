# OpenContinuity

**Move your data. Keep its meaning. Verify the result.**

OpenContinuity is an early-stage open-source tool for independently verifying the integrity of personal data migrations across digital ecosystems.

Moving a file is not the same as preserving the information it contains. Changes in numeric locale, units, time zones, record identifiers, schema and export coverage can silently alter a dataset. OpenContinuity aims to make those changes visible and reproducible before a user relies on the migrated data.

## Quick start — CSV audit prototype

Requires Python 3.12 or later. There are no third-party runtime dependencies. From the repository root:

```sh
python -m opencontinuity audit examples/source.csv examples/target.csv \
  --source-profile decimal_comma --target-profile decimal_point --mode preflight
```

The demonstration should exit with code **1** and produce a JSON receipt with one modified, one equivalent, one missing, and one unexpected record. The nonzero status is intentional: the fixture represents a migration with discrepancies.

Save a receipt to a new file using shell redirection (choose a path distinct from either input). By default the JSON omits record IDs, measurement values, timestamps and input paths. Use `--include-values` only for a private investigation; it exposes record identities and values.

### Recheck a receipt

```sh
python -m opencontinuity verify receipt.json examples/source.csv examples/target.csv
```

The `verify` command rechecks a stored receipt against caller-supplied source and target files: it verifies artifact digests and sizes, adapter and policy versions, reruns reconciliation and compares the regenerated report against the stored one, reporting tampering or mismatched input without exposing personal values. Exit codes: **0** the receipt matches the supplied files; **1** verification completed with mismatches; **2** fatal receipt or input error. Like the audit itself, verification does not authenticate provenance; it rechecks the supplied artifacts against the stored receipt.

### Graphical workspace (local, read-only)

```sh
python -m opencontinuity.workspace_app
```

The workspace is a local Tkinter application (standard library only, no extra dependencies) that presents the same audited engine as the CLI: pick two local artifacts, choose source/target profiles and the matching policy, optionally include record values, and review coverage, discrepancy groups with row references and record details. A minimized JSON receipt can be exported from the window. It makes no network calls, sends no telemetry and never writes to the input artifacts. Requires a Python with Tkinter (`python-tk` on macOS, `python3-tk` on Debian/Ubuntu); without it the command prints installation guidance and exits **2**. The headless engine is also exposed as a CLI subcommand:

```sh
python -m opencontinuity workspace examples/source.csv examples/target.csv \
  --source-profile decimal_comma --target-profile decimal_point --mode preflight
```

```sh
python -m unittest discover -v
```

## Apple Health XML — experimental adapter

Compare two extracted `export.xml` files, or an XML file with a mapped CSV. The repository provides only synthetic fixtures.

```sh
python -m opencontinuity audit examples/apple-health-source.xml examples/apple-health-target.xml \
  --source-profile apple_health_xml --target-profile apple_health_xml \
  --match-by point-time --mode preflight
```

This demonstration should exit **1** with one modified, one equivalent, one missing and one unexpected observation. For an independently obtained destination export, select `--mode supplied-destination`; the tool cannot authenticate the export's provenance.

Apple Health records may lack a shared persistent identifier. XML input therefore requires an explicit `--match-by point-time` policy: compare candidate observations by type and exact UTC-normalized point timestamp, independent of value. Colliding candidates remain unresolved. A change in type or timestamp becomes missing/unexpected rather than an inferred pair. This policy does not establish that two observations originated with the same device or source. A CSV file used with this policy is matched by candidate time/type, not its CSV ID.

The adapter currently supports `HKQuantityTypeIdentifierBodyMass` in kg and `HKQuantityTypeIdentifierBodyFatPercentage` in %. Both start and end must identify the same explicit instant. Other types, units, intervals and top-level objects (e.g. workouts and correlations) remain unsupported and make coverage partial. Personal profile and export metadata (`Me`, `ExportDate`), source/device/creation metadata, and nested metadata are excluded from the scalar measurement comparison; a pass is not whole-export equivalence. XML locators are one-based ordinals of counted top-level records/objects, excluding those two metadata descriptors.

XML limits are 64 MiB, 500,000 counted objects, 1,000,000 total elements, depth 32 and 4,096 characters per field. Internal element/attribute declarations are accepted for compatibility; entity declarations and external DTDs are rejected. No archive extraction, direct HealthKit access or write-back is supported.

### Supported prototype scope

- UTF-8 CSV with exactly five uniquely named headers: `record_id,type,observed_at,value,unit` (column order may differ).
- Explicit `decimal_comma` (semicolon delimiter) or `decimal_point` (comma delimiter) profile; no grouping or scientific notation.
- `body_mass` in kg with an explicitly declared lb equivalence (exact Decimal factor 2.2046226218, canonical kg) and `body_fat_percentage` in percent. Undeclared units and other types are unsupported and reported, not silently normalized. A converted record keeps its original unit and raw value in the receipt; a declared conversion that yields an equal canonical value compares as equivalent, while an undeclared unit change at equal canonical value is reported as modified.
- CSV uses explicit shared IDs by default; the opt-in point-time policy is a bounded candidate match for scalar observations. Full timezone offsets or `Z` are required; timestamps are normalized to UTC with up to microsecond precision.
- Exact decimal comparison, detection of modified, missing, unexpected, duplicate, invalid and unsupported records, and per-side reconciliation accounting.
- Default CSV input limits: 8 MiB, 100,000 records and 4,096 characters per field per file. Over-limit and structurally invalid input fail without partial success.
- `preflight` or `supplied-destination` verification mode; a destination artifact is supplied by the caller and its provenance is not authenticated.

Exit codes: **0** completed within declared scope with no unresolved differences; **1** completed with discrepancies or incomplete coverage; **2** fatal input or usage error.

No source records are modified or uploaded by the application. File hashes are evidence of matching bytes, not proof of clinical accuracy or authenticity. Even minimal receipts can contain sensitive metadata; review before sharing.

### Benchmark suite

```sh
python3 -m benchmarks.run            # text report (exit 0 when all datasets match)
python3 -m benchmarks.run --json     # machine-readable summary
```

Four synthetic datasets (`benchmarks/datasets/`) with per-record expected outcomes exercise locale/precision, declared unit conversion, timestamp offsets and a clean unconditional pass. The runner reports recall and false-positive rate for known-change detection through the same audited engine as the CLI and GUI. See [benchmarks/README.md](benchmarks/README.md) for the manifest format and methodology.

## Roadmap: what we are building

- A source-agnostic, local-first verification engine and command-line interface.
- Explicit, versioned mappings from source records to a canonical representation.
- A reconciliation report that separates identical, transformed, missing, extra, duplicate, ambiguous and unsupported records.
- Machine-readable verification receipts and an SDK for integrating independent validators into other applications.
- An optional AI-assisted mapping workflow in which a proposal must pass deterministic validation and human review before use.

The verification layer is an independent component: existing importers and aggregators can use it without replacing their own storage, API or user interface.

## First use case

Health export portability: compare a source export with an independently obtained destination export or a generated migration artifact and detect losses, unexpected zero values, decimal separator mistakes, unit changes and timestamp mismatches.

The prototype supports explicitly mapped CSV files and experimental direct ingestion of selected scalar measurements from Apple Health XML. Other integrations are proposals, not supported products. OpenContinuity will not diagnose medical conditions, modify source systems, or claim to certify clinical accuracy.

## A simple example

An input export contains a body mass measurement of `72,4 kg` in a Portuguese locale. A faulty importer produces `0 kg` instead. The prototype reports a modified value, records the changed field and source/target row references, and prevents a passing reconciliation result. The examples directory contains synthetic records illustrating this scenario.

## Project status

**Prototype v0.2.0a1.** The CSV parser, experimental Apple Health XML adapter, deterministic reconciler, local CLI and JSON receipt are implemented as an alpha, with explicit declared unit conversions for body mass (lb to kg), a local read-only Tkinter workspace with receipt export, a reproducible synthetic migration benchmark suite (100% recall, 0% false-positive rate on the shipped datasets) and a stable public SDK ([guide](docs/sdk.md)). Automatic migrations, broader health type/unit support and AI-assisted mapping remain planned. The repository makes no claim about user counts, download statistics, external contributors or compatibility beyond what is explicitly implemented and tested.

## Documentation

- [SDK guide](docs/sdk.md)
- [Technical design](docs/design.md)
- [Roadmap](docs/roadmap.md)
- [First prototype implementation plan](docs/implementation-plan.md)
- [Security and privacy model](docs/security-and-privacy.md)
- [Contributing](CONTRIBUTING.md)
- [Synthetic migration scenario](examples/README.md)

## License

Licensed under the [Apache License, Version 2.0](LICENSE).

## Principles

User ownership · Local processing by default · Explicit loss reporting · Reproducibility · Open interfaces · No silent repair
