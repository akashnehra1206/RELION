# REL-005: Automated repository discovery

RELION can register approved repositories and scan them using its existing read-only GitHub integration.

## Register a repository

All discovery endpoints require the `X-RELION-GITHUB-INGESTION-KEY` header.

Actions-backed repository:

```http
POST /api/v1/github/discovery/repositories
Content-Type: application/json
X-RELION-GITHUB-INGESTION-KEY: <key>

{
  "repository": "akashnehra1206/playwright-typescript-automation-framework",
  "project": "playwright-typescript-automation-framework",
  "framework": "playwright",
  "source_type": "actions",
  "branch": "main",
  "artifact_name": "playwright-relion-report"
}
```

Committed report repository:

```http
POST /api/v1/github/discovery/repositories
Content-Type: application/json
X-RELION-GITHUB-INGESTION-KEY: <key>

{
  "repository": "akashnehra1206/Cypress-Automation",
  "project": "Cypress-Automation",
  "framework": "cypress",
  "source_type": "repository",
  "branch": "main",
  "report_path": "mochawesome-report/mochawesome.json"
}
```

## Scan

- `GET /api/v1/github/discovery/repositories` lists registered sources and their cursors.
- `POST /api/v1/github/discovery/scan` scans enabled sources.
- Actions sources inspect up to 20 recent workflow runs on the configured branch and ingest runs newer than the stored run ID.
- Repository sources resolve the configured branch to its current commit and ingest the report only when the commit changes.
- Existing ingestion services perform report parsing, provenance capture and persistence. Existing fingerprint deduplication remains in effect.
- Discovery is read-only against GitHub. It does not modify workflows, branches, commits or repository files.

The scan endpoint is an explicit trigger in this milestone. A continuously running scheduler is deliberately not enabled yet; production scheduling needs a single-worker/leader strategy so multiple API workers do not race on the same discovery cursor.
