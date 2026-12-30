# Synthetic reconciliation example

These fixtures do not contain real health data. They illustrate a planned CSV adapter and are not evidence of a working verifier.

The source and target both contain an explicit stable synthetic record key. The source uses a semicolon delimiter and Portuguese numeric locale; the destination uses comma-delimited CSV and decimal dot.

Expected primary outcomes:

| ID | Expected |
|---|---|
| mass-001 | MODIFIED — 72.4 kg became 0 kg. |
| mass-002 | EQUIVALENT / IDENTICAL CANONICAL VALUE — 71.8 kg matches after locale normalization. |
| mass-003 | MISSING — no target record. |
| mass-004 | UNEXPECTED — no source record. |

This example should not produce a passing result. The exercise will be converted into an automated fixture test when the CLI and mapping contracts are implemented.
