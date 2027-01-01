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


## REL-018.4: Framework exporters

The exporter API downloads records from the persisted `test_data_records` table. It does not regenerate data during export and does not read execution history, customer execution data, or benchmark fixtures.

### Supported formats

| Target framework | Format | Output |
| --- | --- | --- |
| Playwright TypeScript | `playwright_json` | JSON fixture envelope |
| Playwright TypeScript | `playwright_typescript` | TypeScript module with a typed-constant-friendly fixture |
| Selenium Java | `selenium_json` | JSON fixture envelope |
| Selenium Java | `selenium_java` | Java class exposing `List<Map<String, Object>>` records |
| Cypress JavaScript | `cypress_json` | JSON fixture envelope for `cy.fixture()` |
| Cypress JavaScript | `cypress_javascript` | CommonJS JavaScript fixture module |

### Export guarantees

- Export formats must match the framework selected by the dataset.
- Datasets must be generated and ready before they can be exported.
- Records are exported in their persisted zero-based record order.
- JSON exports include dataset identity and synthetic provenance alongside all records.
- TypeScript, Java, and JavaScript outputs preserve each record field and value, including nulls.
- The response includes synthetic data-class, origin, and generator-version headers.
- Exporting is read-only; it does not update dataset state or write to execution history.

### API

`GET /api/v1/test-data/datasets/{dataset_id}/export?format={format}`

The response is a downloadable file. Supported format values are listed in the table above.

### Verification

Exporter API tests cover all six formats, persisted record contents, provenance metadata, download headers, missing datasets, datasets that have not been generated, and framework/format mismatches.
