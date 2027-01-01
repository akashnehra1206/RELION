# RELION

Framework-independent QA productivity and test intelligence platform.

## Current architecture

- Streamlit frontend
- FastAPI ingestion and analytics API
- MySQL 8.4 persistence
- SQLAlchemy ORM and Alembic migrations
- Pydantic canonical report contract
- Read-only GitHub Actions artifact and committed-report ingestion
- Repository discovery with a configurable polling scheduler
- Quality Lab with execution analytics, recurring failure clusters, failure trends and flaky-test candidates

## Ingestion paths

1. Manual JSON and JUnit XML upload with preview and persistence.
2. GitHub Actions artifact ingestion.
3. GitHub repository report ingestion from a pinned commit.
4. Registered repository discovery, manually or through the optional scheduler.

All operational report adapters converge on the shared normalisation, deduplication and persistence pipeline. RELION currently accepts JSON and JUnit XML report files; it does not ingest arbitrary Allure report bundles, screenshots, videos or traces.

## Local development

Requires Python 3.11+ and Docker Desktop.

```bash
cp .env.example .env
docker compose up -d mysql
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn relion_api.main:app --reload
```

In another terminal:

```bash
streamlit run frontend/streamlit_app.py
```

- API health: http://localhost:8000/health
- API docs: http://localhost:8000/docs

## Automation Studio

Automation Studio provides a framework-aware test-generation API and Streamlit workspace for Playwright TypeScript, Selenium Java and Cypress JavaScript. It accepts a natural-language scenario, optional repository conventions and constraints, then returns a generated draft with assumptions, dependencies and review notes.

Configure `OPENAI_API_KEY`, `RELION_OPENAI_MODEL` and optionally `RELION_OPENAI_BASE_URL` in the API environment. Generated code is for engineer review only: this slice does not execute generated tests or write to connected repositories. See [the Automation Studio architecture](docs/architecture/rel-017-automation-studio.md).

## Quality Lab

The Quality Lab reads executions persisted in MySQL. It includes execution summaries, framework coverage, recurring failure clusters, daily failure trends, flaky-test candidates, execution detail and ingestion provenance.

Execution data is classified as `real`, `synthetic`, `benchmark` or `legacy_unclassified`. The API assigns the deployment environment from `RELION_ENV`; users cannot override it during upload. Quality Lab provides inventory counts by class, environment and ingestion origin, plus data-class/environment filters across execution analytics. Existing records without trustworthy lineage remain `legacy_unclassified`, not silently relabelled as real.

Manual uploads default to real data. Benchmark and synthetic uploads require `RELION_ALLOW_NON_REAL_INGESTION=true`; keep this disabled in production. No automatic benchmark import or bulk-delete operation is provided. See [data lineage and Quality Lab controls](docs/architecture/data-lineage-and-quality-lab.md).

Failure categories are deterministic diagnostic suggestions based on captured error evidence. They are not confirmed root causes.

## Failure-intelligence benchmark assets

Benchmark assets are kept separate from operational MySQL project data.

- The synthetic failure corpus currently contains 13 fictional scenarios for classifier tests.
- The external source registry tracks five candidate repositories.
- Five authored JUnit XML examples from two licensed repositories are acquired, hash-pinned and approved for the current fixture set.
- The remaining candidate repositories are not equivalent to acquired datasets. Some have unresolved licence gates and remain reference-only.
- Benchmark fixtures are not automatically loaded into the operational Quality Lab.

See [the source registry](docs/architecture/rel-008-source-registry.md) and [the Failure Intelligence architecture](docs/architecture/rel-008-failure-intelligence.md) for provenance and licence rules.

## CI checks

GitHub Actions installs the development dependencies, runs Ruff lint checks, validates the benchmark manifest and runs the pytest suite.

## Product principles

- Preserve genuine test failures. Never turn failures into passes to make CI green.
- Separate test execution outcome from report-ingestion outcome.
- Retain source provenance and original report evidence metadata.
- Deduplicate repeated delivery of the same execution.
- Never upload source code, secrets or unrelated local files by default.
- Keep external benchmark assets separate from operational project data.
