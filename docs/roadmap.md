# Six-month development roadmap

This is a proposed schedule from the start of active development, not a claim of completed work or guaranteed adoption. Public releases should follow actual testing. Prioritize the tested CLI, SDK and health adapters; desktop, AI and extra domains are stretch goals if engineering capacity is constrained.

| Month | Deliverables | Acceptance / evidence |
|---|---|---|
| 1 | Canonical envelope, versioned mapping schema, CLI scaffold, initial synthetic fixtures, developer documentation. | Reproduce changed and missing values in a controlled source/target fixture; no input mutation; CI on supported Python versions. |
| 2 | Hardened Apple Health XML and CSV adapters, locale/unit/timezone profiles, explicit matching and reconciliation. | Tests cover decimal comma/dot, zeros, duplicates, unit equivalence, timestamp offsets, malformed input and unsupported records. |
| 3 | Versioned JSON receipt, human-readable report, Python SDK, packaging and documentation. | Repeatable fixture audits, documented exit codes, package install smoke tests; initial public alpha if ready. |
| 4 | Local desktop interface for file selection, review and export; accessible report interaction. | Usability tests with synthetic data; verify UI and CLI produce the same outcomes. |
| 5 | Adapter developer kit and schema-extension workflow; experimental AI-assisted schema mapping with review gate. | A sample independent adapter and schema-only offline proposal path; review security and injection handling. |
| 6 | Stabilize interfaces, release candidate, publish migration benchmark suite, docs and contributor starter issues. | Reproducible benchmark commands, threat model review, tested release artifacts and compatibility matrix. Assess feedback before adding an experimental non-health domain. |

## Measurement

Publish real metrics only after they exist. Track:

- **Fixture coverage:** supported mapping/error cases, with expected outcome per fixture.
- **Reconciliation accounting:** the recognized, invalid, excluded and unsupported populations on both sides are explained.
- **Known-change detection:** recall and false-positive rate on seeded semantic changes in synthetic benchmark datasets.
- **Reproducibility:** identical test inputs/settings produce equivalent deterministic results.
- **Performance:** wall time, peak memory and input size on a documented machine.
- **Ecosystem adoption:** distinct external contributors, merged PRs, downstream repositories, releases and package downloads when available.

No arbitrary target is promised as achieved; benchmark methodology and raw synthetic fixture definitions should be public. Release and adoption goals are subject to quality and actual community uptake.
