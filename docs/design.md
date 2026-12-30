# OpenContinuity — Technical design proposal

**Version:** 0.1 (design proposal)  
**Date:** December 30, 2026  
**Status:** Design proposal; Apache-2.0 license approved. Implementation milestones will be validated before releases.

## 1. Intent

OpenContinuity seeks to make a personal data migration independently testable. A person should be able to compare the data they had with the data they received and understand exactly what survived, changed, disappeared, or cannot be verified. An application developer should be able to use the same engine as a library or CI check.

The central product is not another personal-data aggregator. It is an independent reconciliation and verification layer that can sit beside existing importers, exporters, and storage platforms.

### Users and use cases

| User | Need |
|---|---|
| Individuals | Detect unexpected loss or corruption before trusting a new application. |
| Application developers | Test migrations and schema changes against known synthetic fixtures. |
| Open-source connector maintainers | Validate data normalization consistently across different sources. |
| Researchers and data engineers | Create reproducible, inspectable transformation and reconciliation results. |

### Goals

- Build a portable, local-first core with an inspectable mapping format.
- Detect data loss and semantic changes using deterministic rules and clearly defined uncertainty.
- Provide an independent comparison of source and target artifacts, including source file hashes and mapping versions.
- Make the verifier reusable through a command-line interface (CLI), Python SDK and documented JSON receipt format.
- Offer a graphical product for nontechnical users after validating the engine.
- Support contributions of synthetic test fixtures and adapters without requiring contributors to share private records.

### Non-goals and anti-goals

- No universal platform access, unauthorized scraping, private API bypass, or automated login circumvention.
- No automatic modification of original health records or clinically consequential advice.
- No claim that a matching export proves a device measured a value correctly, or that hashes authenticate underlying facts.
- No unconditional inference of a decimal locale, missing timestamp offset, identity, unit or ambiguous schema.
- No silent deletion or correction, private-data telemetry, compulsory cloud access, or vendor-exclusive runtime.
- No promise that all services permit data import or produce complete destination exports.

## 2. Product approach and tradeoffs

| Approach | Strength | Limitation |
|---|---|---|
| Universal consumer data vault | Attractive central application | High integration and security burden; duplicates aggregators and delays the key verifier. |
| AI-only conversion assistant | Fast flexible mapping proposals | Nondeterministic outputs, hard to audit, and unsuitable as a source of truth for migrations. |
| Independent deterministic verifier + optional assistants | Testable, modular, reusable, and local-first | Requires explicit schemas and careful matching; initial supported scope is deliberately narrow. |

**Recommended:** the third approach, with the health-export scenario as a narrow first implementation. Existing data standards and aggregators should be integrated where appropriate rather than unnecessarily replaced.

## 3. Product experience

1. Select a source export and a destination export or candidate migration artifact. No account connection is needed for the initial file-based workflow.
2. Select or confirm the adapter, locale, timezone handling and mapping policy. An unknown schema can be inspected; it cannot silently pass.
3. Run a read-only audit. The application shows file counts, recognized records, excluded and unsupported records, invalid entries, and the mapping version.
4. Review the reconciliation:

   - **Identical** — canonical values and relevant identity/time attributes agree.
   - **Equivalent transform** — a declared unit/time/format transformation reconciles the values.
   - **Modified** — matched record differs outside the declared exact/tolerance policy.
   - **Missing / unexpected** — record observed on only one side.
   - **Duplicate / ambiguous** — matching cannot be trusted without resolution.
   - **Unsupported / invalid** — parser has not produced an eligible canonical record.

5. Inspect original evidence references, rule outcomes, and suggested corrective actions. The user approves any changed mapping, not a hidden auto-repair.
6. Export a local HTML or JSON report and a portable verification receipt. Redacted sharing is explicit; unredacted reports can contain sensitive data.
7. If the destination supports export, obtain a fresh destination snapshot and audit again after migration. If it does not, label the result **preflight only** rather than claiming end-to-end verification.

The future desktop interface will use a clear task flow: imports and mappings on one side, summary counts at the top, a filterable record comparison in the center, and detailed evidence on selection. It is a verifier first, not a health dashboard.

## 4. Architecture

```mermaid
flowchart LR
    A[Source export] --> B[Source adapter]
    C[Target export or candidate artifact] --> D[Target adapter]
    B --> E[Canonical source records]
    D --> F[Canonical target records]
    E --> G[Deterministic reconciliation engine]
    F --> G
    H[Versioned mapping and policy] --> B
    H --> D
    H --> G
    G --> I[Human-readable report]
    G --> J[Portable JSON receipt]
    K[Optional AI mapping proposal] --> L[Review and deterministic validation]
    L --> H
```

### Proposed modules

| Module | Responsibility |
|---|---|
| Core | Strict canonical types, Decimal arithmetic, schema and mapping validation, normalization, record identity and error taxonomy. |
| Verify | Exact comparison, explicit equivalence policies, ambiguity management, reconciliation accounting, receipt generation. |
| Connect | Versioned file-based source/target adapters, with separate authorization boundaries for any future live connectors. |
| CLI / SDK | Stable public developer entry points, output conventions and exit codes. |
| Desktop | Local, accessible review experience; thin client of the same engine, not an alternative implementation. |
| Vault (later) | Optional local, encrypted project persistence and retention controls. |
| AI (later) | Draft and explain candidate mapping rules; no privileged execution path and no authority to waive validation. |

### Proposed implementation

Python 3.12+ for the core and CLI, using decimal arithmetic, explicit ISO 8601 parsing and a restricted, schema-validated mapping model. A Python-first SDK enables rapid adapter development and tests. JSON-based interoperability avoids language lock-in. Lightweight packaging and dependency minimization are priorities. Use a hardened XML parser for untrusted exports, not an XML parser configured to expand arbitrary external entities.

A later desktop shell can be selected after the core API stabilizes. The design does not commit to a UI framework, storage service, cloud vendor or commercial model. Default processing is local and offline where input files have already been provided.

## 5. Record model and mapping

The shared record envelope contains:

- `domain`, `type`, `schema_version` — namespaced record kind and version.
- `identity` — stable external ID where present; otherwise connector-specific candidate match key, never presented as guaranteed identity.
- `observed_at` — normalized time plus original representation and timezone provenance.
- `value` and `unit` — exact decimal string for quantitative data, with original raw value and raw unit preserved in local records.
- `source_ref` — artifact digest, adapter version and record locator.
- `attributes` — domain-specific schema-controlled fields.
- `mapping_ref` — mapping ID and version with digest.

The model is an envelope, not a replacement for domain schemas. Health adapters should assess reuse of Open mHealth and FHIR representations where appropriate. Mapping rules must declare source and target fields, locale/decimal interpretation, unit transform, timestamp semantics, missing value behavior, matching strategy and comparison policy. Unknown fields and rejected records are accounted for rather than dropped silently.

### Identity and reconciliation

Use stable shared identifiers when available. Otherwise, apply a declared composite matching policy based on valid shared fields (e.g. record type and normalized time). Detect collisions and nonunique candidates rather than arbitrarily joining records. Pair only unambiguous candidates. Changed values cannot be masked by using the measurement value itself as the sole match key.

Classify record outcome once at the primary reconciliation level and attach structured secondary findings. Account for the source and target record populations separately, including unsupported, invalid and duplicate groups. Duplicate records must not be silently deduplicated; both sides preserve multiplicity and references.

Exact decimal comparisons are default. Any precision tolerance must be a named, unit-aware, user-visible policy; missing or invalid values do not become zero. Explicit unit transforms must use tested conversion factors and preserve source precision. Offset-less times must not be interpreted using ambient machine timezone without an explicit source rule.

### Initial health scenario

- Read-only input: exported Apple Health XML and mapped CSV files.
- Focus types: body mass and body fat percentage; additional types enter only with explicit schemas and tests.
- CSV locale profiles include decimal dot and decimal comma when delimiters/quoting are unambiguous.
- Candidate target is a canonical JSON/CSV artifact or separately exported mapped CSV. Direct write-back to Apple Health is out of scope for the first validation milestone.
- Unsupported Apple Health record types are counted and reported.

### Initial adapter contracts and accounting

- Apple Health XML adapter: inspect exported `Record` entries; recognize only explicitly mapped quantitative record types and the attributes needed for value, unit, observed time and source identity. Preserve differing start/end times where available; do not guess missing offsets. Record unsupported kinds separately. Confirm the actual export grammar against representative synthetic structures before release.
- CSV adapter: require a versioned column mapping and an explicit delimiter/decimal-locale profile. Initial profiles are semicolon-delimited, decimal-comma CSV and comma-delimited, decimal-dot CSV. Require an explicit timestamp parser policy. Reject malformed quoting, repeated column headers, ambiguous numeric separators, unsupported units and missing required fields.
- The first canonical output is JSON Lines with UTF-8 records (one validated record envelope per line); the CSV target adapter maps the source or destination export into that same model. The versioned JSON schema and sample records will be finalized alongside the initial implementation.
- For comparable types, distinguish exact time instants, interval bounds and declared precision. Never merge distinct records solely because their rounded dates agree. A declared time tolerance, when permitted, must remain visible and must not hide competing candidate matches.
- Reconcile counts independently on each side: input records = records represented in matched pairs + unmatched records + records in unresolved duplicate/ambiguous groups + rejected/unsupported/excluded records. Ensure this equation is testable without relying on any aggregate match percentage.
- Coverage status is explicit (complete-for-declared-scope, partial, or failed). A run with excluded, unsupported, invalid or ambiguous records is not an unconditional pass, even if every recognized match is equivalent.
- Sort normalized findings by stable record type, explicit identity or candidate key, normalized time, and source location. Sort multi-record ambiguity groups by stable locators. Never depend on dictionary iteration order, system locale or ambient timezone.
- Before accepting public input, implement bounded streaming parsing, including caps on total file size, record count, per-field length, XML nesting and resource consumption. Publish tested limits with the release and reject files beyond them rather than truncating.

## 6. Verification receipts

The versioned receipt should include:

- source/target artifact digests (SHA-256 over input bytes), file sizes and adapter versions;
- schema, mapping and comparison policy identifiers and digests;
- deterministic reconciliation counts, outcome records and stable references;
- limitations, unsupported records, rejected records and ambiguity accounting;
- software version, verification mode (preflight vs independently supplied destination), and optional verification timestamp.

Keep deterministic content separate from run-specific metadata. The same files, adapters, mapping and policy should yield equivalent deterministic results. Define JSON canonicalization before signing or hashing a receipt body. A digest supports later comparison with the same bytes, not an assertion about who created the file, whether the original source was complete, or clinical truth. Optional digital signing or external attestation is future work. Shared receipts must support redaction and must not expose raw records by default.

### CLI contract (proposed)

```text
opencontinuity inspect SOURCE --adapter auto
opencontinuity audit SOURCE TARGET --source-adapter apple-health --target-adapter csv --mapping mapping.json --report report.json
opencontinuity verify-receipt report.json --source SOURCE --target TARGET
```

Proposed exit codes: 0 = completed, no unresolved findings under policy; 1 = completed with discrepancies, exclusions or ambiguities requiring review; 2 = usage, parsing, configuration or execution failure. A partial audit must never exit with an unconditional pass. Verification mode remains explicit even when a preflight audit has no discrepancies.

## 7. Optional AI boundaries

An AI system may propose a mapping or explain a report. It may not execute instructions embedded in exports, bypass rules, approve a mapping, determine medical meaning, or alter original files. A candidate mapping is data validated against an allowlisted schema and tested using synthetic fixtures before application. Keep external model use disabled by default. If a remote model is explicitly chosen later, show what information is being shared and require user approval; ideally send only sanitized schema metadata, not raw records. Local models may be supported as replaceable providers.

## 8. Acceptance tests

The first implementation must demonstrate these properties with synthetic data:

1. A Portuguese decimal comma is parsed by an explicitly selected locale, not guessed.
2. A changed value such as 72.4 to 0 is flagged as modified, not treated as benign.
3. A missing value is distinguishable from zero; unsupported data remains visible.
4. A supported unit conversion produces an equivalent result with the rule recorded.
5. Equivalent timestamps with explicit offsets reconcile; missing or ambiguous offsets do not silently pass.
6. Missing, extra and repeated records are accounted for; ambiguous candidate groups are flagged.
7. Identical files/settings generate reproducible audit outcomes; changed bytes change the corresponding digest.
8. Malformed and untrusted input fails within parser resource limits; no external fetch or source mutation occurs.
9. A target generated by the tool is identified as a preflight artifact, not evidence of an actual third-party import.
10. CI runs using synthetic public fixtures only.

## 9. Scope expansion

The minimum viable public release is a tested CLI and SDK for independent health-export verification. The desktop UI, experimental AI mapping, Vault and further data domains are stretch goals, not prerequisites for the first useful release.

Once the health verifier is reliable, add adapter contracts for AI conversation exports, then evaluate other data domains such as finance and productivity. A new domain requires a schema, mapping policy, synthetic fixtures, documented coverage, and a threat/privacy review. Direct service connectors, encryption and desktop distribution are separate milestones. No integration is declared supported until its tests and documentation are available.

## 10. Prior art and positioning

Open Health Sync demonstrates the value of normalizing health records across sources, serving established formats and exposing APIs. OpenContinuity instead focuses on independent verification of the transformation result, including missing/different/ambiguous records and testable migration policies. It should be able to complement such aggregation projects rather than compete on connector count. See https://github.com/soma-intelligence/open-health-sync.

The positioning is a proposed focus, not evidence that no overlapping tool exists. Before publishing a release, compare relevant reconciliation, data-quality and migration-testing libraries and seek feedback from their maintainers on interoperability.

## 11. Success criteria

Technical: explicit reconciliation accounting, reproducible fixtures, no silent data loss, clear verification limits, and a stable developer contract. Ecosystem: real third-party integrations and contributions, tracked publicly and without inflated metrics. The project starts at specification stage; later milestones depend on implementation and external adoption.
