# Experimental Apple Health XML adapter

The adapter extends the existing local audit tool without changing original files, issuing network calls, requiring HealthKit access or uploading personal exports. It accepts extracted UTF-8 XML artifacts; do not commit actual personal records.

## Explicit coverage

- Two discrete scalar types: Apple body mass (kg) and body fat percentage (%).
- Apple-style timestamps with full numeric offset. Start and end must identify the same instant.
- Decimal-point quantities compared exactly. No medical interpretation. The declared unit equivalences (body mass lb to kg, factor 2.2046226218) apply here too; other units stay unsupported.
- Type/time candidate keys are deterministic and exclude values. The policy does not authenticate record identity; equal-key collisions cannot be resolved automatically.
- Unknown top-level objects, unsupported type/unit/interval and invalid data are counted. ExportDate and Me are excluded descriptors, as are creation/source/device and nested metadata. Nested objects inside unsupported top-level structures are not independently mapped.
- Each XML locator is an ordinal of a counted top-level object, not a byte offset or a persistent HealthKit identifier.

## Threat model

Apple XML files commonly contain internal element/attribute declarations. A bounded Expat event parser accepts these declarations, ignores DTD-supplied defaults, and rejects entity declarations, external DTDs, skipped/external entity references and non-CDATA redefinitions of measurement attributes. Unrelated namespaces cannot masquerade as supported elements; unexpected text or nested objects inside supported measurements and excluded descriptors are rejected. The parser uses explicit UTF-8 input, file-size, record, element, nesting, attribute and field bounds. It processes only regular files, never extracts archives or accesses the network.

## Integration

Use the experimental XML profile with an explicit `--match-by point-time`. XML/XML and XML/CSV comparisons use the same candidate policy, and a CSV/CSV comparison retains exact explicit-ID behavior by default.

The public test files are synthetic and illustrate the observed structure of typical Apple Health exports only. The adapter has not been tested on every Apple Health version or on large personal exports. Broader schemas, unit conversion and large-export streaming beyond the current bounds are future tasks.
