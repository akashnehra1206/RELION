# RELION execution data lineage

## Data classes

Every newly persisted execution carries a `data_class` value:

- `real`: execution reports received from manual uploads or connected CI/repositories.
- `synthetic`: generated or fabricated reports used for development and scale testing.
- `benchmark`: externally sourced, reviewed reports used for parser and intelligence evaluation.
- `legacy_unclassified`: older executions whose origin cannot be established from stored metadata.

The first three values are stored in `executions.metadata_json`. Existing records are not backfilled as real because that would invent provenance.

## Environment and origin

The API assigns `environment` from `RELION_ENV` (development by default). The user interface cannot override this value. `data_origin` and `source_type` record the ingestion path. The ingestion observation continues to retain the original filename, source reference and content SHA-256.

## Ingestion controls

Manual upload defaults to `real`. Benchmark and synthetic uploads are rejected unless `RELION_ALLOW_NON_REAL_INGESTION=true` is set on the API. Keep this false in production. GitHub ingestion is classified as real and receives the deployment environment from the API configuration.

The report fingerprint includes data class and environment, so identical report bytes assigned to different classes/environments do not collapse into one execution.

## Quality Lab

- The data inventory endpoint reports counts by class, environment and origin.
- Execution listing, overview, failure clusters and failure trends accept data-class and environment filters.
- Execution detail and explorer rows expose the classification and origin.
- Inventory is independent of the active dashboard filter so operators can see the full data composition.

## Removal and isolation

No bulk-delete operation is provided by this change. Data classification and provenance make later targeted cleanup possible, but deletion must be implemented as a separately reviewed operation that checks execution/test relationships and any derived analytics. Benchmark and synthetic records must never be removed by broad project or date deletion without an explicit class constraint.

Benchmark source files and synthetic classifier fixtures remain in the test fixture corpus. They are not automatically imported into operational MySQL data.
