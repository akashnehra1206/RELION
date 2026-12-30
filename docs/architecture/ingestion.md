# RELION ingestion architecture

## First-class sources
1. GitHub Actions artifacts: pull workflow metadata and report artifacts for frameworks such as Playwright and Selenium.
2. GitHub repository files: pull committed report files pinned to a full commit SHA and retain the Git blob SHA (for example, Cypress Mochawesome JSON).
3. Manual upload: JSON and JUnit XML; retain original file and metadata.
4. RELION Local Agent: background monitor and CLI, both using one shared engine.

## GitHub pull adapters (REL-004)
- `POST /api/v1/github/actions/ingest` accepts a repository and workflow run ID. RELION reads the workflow run, discovers report artifacts, downloads the selected ZIP and parses the preferred RELION JSON or JUnit XML report.
- `POST /api/v1/github/repository/ingest` accepts a repository, full 40-character commit SHA and repository-relative report path. The Contents API request is pinned to that commit, never a moving branch.
- Both endpoints require `X-RELION-GITHUB-INGESTION-KEY`. GitHub API credentials are read only from `RELION_GITHUB_TOKEN` (or `GITHUB_TOKEN`) on the server. Repositories must be explicitly allowlisted in `RELION_GITHUB_ALLOWED_REPOSITORIES`.
- Use a fine-grained GitHub token with read-only Actions and Contents permissions. Do not grant write permissions.
- The Actions adapter prefers artifact names containing `relion` or `report`; if more than one eligible artifact exists, the caller must specify `artifact_name`.
- The repository adapter requires a full commit SHA and records the Git blob SHA, so later changes to the report file cannot alter the imported evidence.
- ZIP and report size limits and path traversal checks apply. Only JSON and JUnit XML are parsed; HTML, screenshots, traces, videos and logs are not yet ingested as binary evidence in this milestone.

## Common processing path
Source adapter -> safe parsing -> framework-specific adapter -> canonical ReportEnvelope -> deduplication -> persistence -> intelligence modules.

## Provenance
Every execution must retain source type, source reference, project, framework, original filename, source commit/run metadata where applicable, ingestion timestamp, and content hash. GitHub-specific run/artifact/blob identifiers are stored in execution metadata and ingestion observations.

## Failure integrity
Do not rewrite failed test outcomes. Report ingestion success/failure is separate from test execution status. Keep failure messages and stack traces. This milestone does not yet download binary diagnostic attachments from report artifacts.

## Deduplication
Use a source-independent execution fingerprint (framework/project + run metadata + report content hash). Preserve source observations separately so the same execution arriving through push and pull is not counted twice.
