# ADR-0001: RELION foundation architecture

Status: Accepted

- Streamlit frontend.
- FastAPI backend.
- MySQL persistence.
- Modular monolith for initial delivery.
- Four ingestion sources: Actions artifact pull, repository report pull, manual upload, and Local Agent.
- Local Agent ships as both background application and CLI using one shared engine.
- JSON is primary canonical ingestion; JUnit XML is cross-framework interchange; HTML and diagnostic artifacts are retained.
- Preserve genuine failures and separate execution status from ingestion status.
- Keep work on feature branches; no merge/deployment without explicit user approval.
