# REL-018.1: Test Data Factory contracts and persistence

## Scope

This foundation slice defines the dataset API contract and MySQL persistence model. It does not generate records or expose CRUD endpoints yet; those are follow-on REL-018 slices.

## Dataset definition

A dataset belongs to a RELION project and has a unique name within that project. Its definition stores:

- Target framework: Playwright TypeScript, Selenium Java, or Cypress JavaScript.
- An ordered field schema with supported scalar types, required flags, descriptions, and optional enum values.
- Target record count (1 to 10,000), optional deterministic seed, tags, and metadata.
- Lifecycle status: draft, ready, or archived.

Field identifiers use portable identifier syntax so later exporters can map them safely into JSON, JavaScript, and Java test data structures. Field names must be unique within a dataset. Enum fields require values; non-enum fields cannot declare enum options.

## Persistence

- `test_data_sets` stores dataset definitions and project ownership.
- `test_data_records` stores generated records separately as JSON rows, with a stable zero-based record index unique within each dataset.
- Deleting a project cascades to its datasets; deleting a dataset cascades to its records.
- Dataset names are unique per project. Record indexes are unique per dataset.
- The model tracks both requested target count and actual generated record count.

## Data handling

The schema stores definitions and records, not credentials. Generated values and any future provider integrations must remain synthetic by default. Real customer execution data must not be mixed with benchmark or synthetic datasets; source classification and lineage will be added in the generation/ingestion slices.

## Verification

Contract tests cover field validation, duplicate names, enum options, tag normalization, and record-count bounds. Model tests cover project scope and database integrity constraints. The migration is additive and has a matching downgrade.
