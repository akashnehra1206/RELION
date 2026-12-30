# RELION database model

## Tables
- `projects`: logical automation projects.
- `executions`: one canonical test run with framework, status, counts, timing, branch/commit and metadata.
- `test_results`: individual test outcomes and failure details.
- `ingestion_observations`: delivery provenance, source reference, filename and content hash.

## Idempotency
An execution fingerprint is derived from project, framework, source execution ID, commit and raw report SHA-256. The unique fingerprint prevents duplicate runs from being counted twice. Each distinct source observation is retained against the canonical execution.

## Failure integrity
Failed tests, error messages and stack traces are persisted as received. Execution status is `failed` whenever the report contains failed tests. Ingestion status is represented separately by the API response and is never used to rewrite test results.

## Migrations
Schema changes are managed through Alembic. Run `alembic upgrade head` after setting `DATABASE_URL`.
