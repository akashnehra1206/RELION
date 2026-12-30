# REL-006: Automated repository discovery

RELION can register approved repositories and scan them using its read-only GitHub integration. The Streamlit discovery workspace supports registration, listing, manual scans, viewing the latest scan response, and enabling or disabling integrations.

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

## Scan and manage integrations

- `GET /api/v1/github/discovery/repositories` lists registered sources, enabled state, cursors and last-check timestamps.
- `PATCH /api/v1/github/discovery/repositories/{integration_id}` accepts `{"enabled": true}` or `{"enabled": false}`.
- `POST /api/v1/github/discovery/scan` scans enabled sources.
- Actions sources inspect up to 20 recent workflow runs on the configured branch and ingest runs newer than the stored run ID.
- Repository sources resolve the configured branch to its current commit and ingest the report only when the commit changes.
- Existing ingestion services perform report parsing, provenance capture and persistence. Existing fingerprint deduplication remains in effect.
- A failed repository scan is returned as an error result for that integration; other integrations continue to be processed.

Discovery is read-only against GitHub. It does not modify workflows, branches, commits or repository files.

## Optional background scheduler

The FastAPI lifespan starts an in-process APScheduler job only when explicitly enabled:

- `RELION_DISCOVERY_ENABLED=false` by default. Set to `true` to enable.
- `RELION_DISCOVERY_INTERVAL_SECONDS=300` by default. Values below 60 seconds are clamped to 60.
- The job scans enabled integrations and logs its result. The scheduler coalesces missed intervals and permits one concurrent instance of the job per scheduler process.

**Deployment constraint:** this scheduler runs inside the API process. Run exactly one API worker and one application replica while it is enabled. Multiple workers or replicas would create competing schedulers and may race on discovery cursors. For horizontal scaling, move scheduling to a dedicated worker or external scheduler before enabling multiple API processes.

## Current limitations

- Actions discovery reads only the latest 20 workflow runs per scan. A long outage or a backlog larger than this window can leave older runs undiscovered; cursor/backfill hardening remains outstanding.
- The API exposes last-check timestamps and latest scan results, but does not yet persist a historical scan audit log.
- Scheduled scan outcomes are written to application logs. Use the manual scan endpoint or Streamlit workspace to inspect an immediate scan response.
