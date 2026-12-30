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

```sh
python -m unittest discover -v
```

### Supported prototype scope

- UTF-8 CSV with exactly five uniquely named headers: `record_id,type,observed_at,value,unit` (column order may differ).
- Explicit `decimal_comma` (semicolon delimiter) or `decimal_point` (comma delimiter) profile; no grouping or scientific notation.
- `body_mass` in kg and `body_fat_percentage` in percent. Cross-unit conversion and other types are unsupported and reported, not silently normalized.
- Explicit shared IDs; no inferred identity matching. Full timezone offsets or `Z` are required; timestamps are normalized to UTC with up to microsecond precision.
- Exact decimal comparison, detection of modified, missing, unexpected, duplicate, invalid and unsupported records, and per-side reconciliation accounting.
- Default input limits: 8 MiB, 100,000 records and 4,096 characters per field per file. Over-limit and structurally invalid input fail without partial success.
- `preflight` or `supplied-destination` verification mode; a destination artifact is supplied by the caller and its provenance is not authenticated.

Exit codes: **0** completed within declared scope with no unresolved differences; **1** completed with discrepancies or incomplete coverage; **2** fatal input or usage error.

No source records are modified or uploaded by the application. File hashes are evidence of matching bytes, not proof of clinical accuracy or authenticity. Even minimal receipts can contain sensitive metadata; review before sharing.

## Roadmap: what we are building

- A source-agnostic, local-first verification engine and command-line interface.
- Explicit, versioned mappings from source records to a canonical representation.
- A reconciliation report that separates identical, transformed, missing, extra, duplicate, ambiguous and unsupported records.
- Machine-readable verification receipts and an SDK for integrating independent validators into other applications.
- An optional AI-assisted mapping workflow in which a proposal must pass deterministic validation and human review before use.

The verification layer is an independent component: existing importers and aggregators can use it without replacing their own storage, API or user interface.

## First use case

Health export portability: compare a source export with an independently obtained destination export or a generated migration artifact and detect losses, unexpected zero values, decimal separator mistakes, unit changes and timestamp mismatches.

The initial prototype supports explicitly mapped CSV files; direct ingestion of exported Apple Health XML is the next planned adapter. Other integrations are proposals, not supported products. OpenContinuity will not diagnose medical conditions, modify source systems, or claim to certify clinical accuracy.

## A simple example

An input export contains a body mass measurement of `72,4 kg` in a Portuguese locale. A faulty importer produces `0 kg` instead. The prototype reports a modified value, records the changed field and source/target row references, and prevents a passing reconciliation result. The examples directory contains synthetic records illustrating this scenario.

## Project status

**Prototype v0.1.0a1.** The CSV parser, deterministic reconciler, local CLI and JSON receipt are implemented as an initial alpha. Apple Health XML, automatic migrations, a stable SDK, desktop UI and AI-assisted mapping remain planned. The repository makes no claim about user counts, download statistics, external contributors or compatibility beyond what is explicitly implemented and tested.

## Documentation

- [Technical design](docs/design.md)
- [Six-month roadmap](docs/roadmap.md)
- [First prototype implementation plan](docs/implementation-plan.md)
- [Security and privacy model](docs/security-and-privacy.md)
- [Contributing](CONTRIBUTING.md)
- [Synthetic migration scenario](examples/README.md)

## License

Licensed under the [Apache License, Version 2.0](LICENSE).

## Principles

User ownership · Local processing by default · Explicit loss reporting · Reproducibility · Open interfaces · No silent repair
