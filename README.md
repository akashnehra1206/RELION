# RELION

Framework-independent QA productivity and test intelligence platform.

## Foundation
- Streamlit frontend
- FastAPI ingestion API
- MySQL persistence target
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
pip install -e ".[dev]"
uvicorn relion_api.main:app --reload
```
In another terminal: `streamlit run frontend/streamlit_app.py`.

This is a foundation scaffold. Manual ingestion currently previews and normalises reports; database persistence and source connectors are subsequent tasks.

## Principles
- Preserve genuine test failures.
- Separate test execution outcome from ingestion outcome.
- Retain source provenance and diagnostic evidence.
- Deduplicate repeated delivery of the same execution.
- Never upload source code, secrets or unrelated local files by default.
