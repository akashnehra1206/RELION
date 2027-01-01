# REL-018: Test Data Factory

## REL-018.1: Contracts and persistence

The foundation slice defines dataset contracts and MySQL persistence. A dataset belongs to a RELION project and stores an ordered field schema, target framework, target count, optional seed, tags, lifecycle status, and metadata. Generated records are stored separately with stable zero-based indexes.

## REL-018.2: Synthetic dataset generation

The generation service creates in-memory records from the dataset field definitions. Supported types are string, integer, number, boolean, date, datetime, email, UUID, and enum.

### Constraints

- Numeric fields support inclusive `minimum` and `maximum` bounds.
- String and email fields support `min_length` and `max_length`.
- Enum fields choose only from the declared options.
- Required fields are always populated. Optional fields may be null.
- Unsupported constraint/type combinations and inverted ranges are rejected by the contract.

### Reproducibility

A supplied seed produces the same records for the same ordered schema and record count. When no seed is supplied, RELION creates a cryptographically random seed and returns it with the result so the generation can be replayed.

### Provenance and isolation

Every generation result carries:
- `data_class: synthetic`
- `data_origin: relion_test_data_factory`
- `generator_version`
- The effective seed and record count

The service is deterministic and self-contained. It does not read customer execution records, benchmark corpus fixtures, or external data sources. It does not write to the database or modify execution history; persistence and API orchestration are separate follow-on work.

## Verification

Tests cover same-seed reproducibility, different-seed variation, replay from an automatically generated seed, all supported field types, field constraints, optional values, invalid schemas, and provenance classification.
