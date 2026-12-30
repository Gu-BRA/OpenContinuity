# Security and privacy proposal

OpenContinuity is designed to work on potentially sensitive personal exports, including health records. Treat every input, adapter mapping and report as untrusted or confidential as appropriate.

## Data handling

- Read-only source and target inputs. Write only to an explicitly chosen output location.
- No mandatory remote service, telemetry, or upload. Optional network features require a separate, explicit consent boundary.
- Default CLI reporting should minimize raw values; reports that include values or identifiable references are private artifacts. Preview a redacted sharing mode and warn that hashes, timestamps and record counts can still reveal information.
- Never commit real personal records, authentication material, health data, financial information, or identifying screenshots to the public repository. Public fixtures must be synthetic.
- The desktop application should provide clear local file retention and removal controls. Do not claim secure deletion on storage media unless the implementation can support that claim.
- Optional encrypted Vault: design and independent review are needed before implementation. Use established cryptographic libraries and OS keystore integration where suitable; do not invent encryption.

## Input and dependency risks

- Disable XML external entity resolution and network fetching. Bound accepted input size, parsing depth, field lengths, record count and processing time where appropriate; use streaming when feasible.
- Do not automatically unpack arbitrary archives. Future archive support needs path traversal, decompression and file-count limits.
- Treat source text as data; especially do not send embedded instructions to an agent as trusted commands.
- Use explicit decimal parsing, unit maps and date policies. Reject ambiguous formats rather than guessing.
- Do not execute scripts or expressions from mapping files. Use a restricted declarative schema with allowlisted operations.
- Future connector tokens must be scoped and stored outside fixtures, logs or receipts; source authentication does not authorize destination writes.
- Review dependencies, pin reproducible development/test environments as practical, and run static checks and synthetic fixture tests in CI.

## Verification limitations

A passing reconciliation means the supported comparison succeeded under the declared policy. It is not proof that the original records were accurate, that excluded data was migrated, that a third party persisted a preflight artifact, or that records have legal/clinical validity. Any unsupported or ambiguous result must be disclosed. OpenContinuity is not a medical device or diagnostic tool.

## Vulnerability handling

A private reporting channel will be established before public executable releases. Do not post confidential records in an issue. Until then report only sanitized reproduction steps for non-sensitive defects.
