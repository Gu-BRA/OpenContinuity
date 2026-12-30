# OpenContinuity

**Move your data. Keep its meaning. Verify the result.**

OpenContinuity is an early-stage project intended for open-source release for independently verifying the integrity of personal data migrations across digital ecosystems.

Moving a file is not the same as preserving the information it contains. Changes in numeric locale, units, time zones, record identifiers, schema and export coverage can silently alter a dataset. OpenContinuity aims to make those changes visible and reproducible before a user relies on the migrated data.

## What we are building

- A source-agnostic, local-first verification engine and command-line interface.
- Explicit, versioned mappings from source records to a canonical representation.
- A reconciliation report that separates identical, transformed, missing, extra, duplicate, ambiguous and unsupported records.
- Machine-readable verification receipts and an SDK for integrating independent validators into other applications.
- An optional AI-assisted mapping workflow in which a proposal must pass deterministic validation and human review before use.

The verification layer is an independent component: existing importers and aggregators can use it without replacing their own storage, API or user interface.

## First use case

Health export portability: compare a source export with an independently obtained destination export or a generated migration artifact and detect losses, unexpected zero values, decimal separator mistakes, unit changes and timestamp mismatches.

The initial target is exported Apple Health XML and explicitly mapped CSV files. Other integrations are proposals, not supported products. OpenContinuity will not diagnose medical conditions, modify source systems, or claim to certify clinical accuracy.

## A simple example

An input export contains a body mass measurement of `72,4 kg` in a Portuguese locale. A faulty importer produces `0 kg` instead. OpenContinuity should report a numeric mismatch, explain the relevant mapping, retain the original source reference and prevent a passing reconciliation result. The examples directory contains synthetic records illustrating this scenario.

## Project status

**Design and specification stage.** The core implementation, CLI, SDK, desktop application and integrations are planned; they are not yet available. The repository makes no claim about user counts, download statistics, external contributors or compatibility beyond what is explicitly implemented and tested.

## Documentation

- [Technical design](docs/design.md)
- [Six-month roadmap](docs/roadmap.md)
- [Security and privacy model](docs/security-and-privacy.md)
- [Contributing](CONTRIBUTING.md)
- [Synthetic migration scenario](examples/README.md)

## License

The proposed license for the implementation is Apache-2.0, subject to maintainer approval before the first code release.

## Principles

User ownership · Local processing by default · Explicit loss reporting · Reproducibility · Open interfaces · No silent repair
