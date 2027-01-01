# Synthetic reconciliation example

These fixtures do not contain real health data. They exercise the initial CSV audit prototype using a fully synthetic migration.

The source and target both contain an explicit stable synthetic record key. The source uses a semicolon delimiter and Portuguese numeric locale; the destination uses comma-delimited CSV and decimal dot.

Expected primary outcomes:

| ID | Expected |
|---|---|
| mass-001 | MODIFIED — 72.4 kg became 0 kg. |
| mass-002 | EQUIVALENT / IDENTICAL CANONICAL VALUE — 71.8 kg matches after locale normalization. |
| mass-003 | MISSING — no target record. |
| mass-004 | UNEXPECTED — no source record. |

This example must not produce a passing result. Run the command in the main README; automated tests assert these outcomes and the nonzero exit status.


## Apple Health XML (synthetic)

`apple-health-source.xml` and `apple-health-target.xml` are fictional exports constructed for testing the two supported scalar types. They contain no real personal data. Both have three measurements; one value is changed to zero, one is equivalent with a different explicit offset and decimal representation, one is missing and one is unexpected.

Use the XML command in the main README. The explicit point-time policy matches candidates, not persistent IDs.
