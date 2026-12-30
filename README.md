# RELION

Framework-independent QA productivity and test intelligence platform.

## Foundation stack
- Streamlit frontend
- FastAPI ingestion API
- MySQL 8.4 persistence
- SQLAlchemy ORM and Alembic migrations
- Pydantic canonical report contract

## Ingestion sources
1. GitHub Actions artifact pull
2. GitHub repository report pull
3. Manual JSON/JUnit XML upload
4. RELION Local Agent (background monitor and CLI)

All adapters converge on a shared normalisation, deduplication and persistence pipeline.

## Local development
Requires Python 3.11+ and Docker Desktop.

```bash
cp .env.example .env
docker compose up -d mysql
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn relion_api.main:app --reload
```
In another terminal: `streamlit run frontend/streamlit_app.py`.

API health: http://localhost:8000/health
API docs: http://localhost:8000/docs

## Current scope
Manual upload supports JSON and JUnit XML preview and database persistence. Execution history and per-execution detail are available through the API. GitHub Actions, repository pull and Local Agent adapters are subsequent implementation tasks.

## Product principles
- Preserve genuine test failures. Never turn failures into passes to make CI green.
- Separate test execution outcome from report-ingestion outcome.
- Retain source provenance and original report evidence metadata.
- Deduplicate repeated delivery of the same execution.
- Never upload source code, secrets or unrelated local files by default.
