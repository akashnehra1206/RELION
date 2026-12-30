# ADR-0003: REL-008 Failure Intelligence integration boundary

- Status: Accepted for REL-008 implementation on the feature branch
- Date: 2026-12-30

## Context
RELION already has a canonical report contract, normalisation service, ingestion adapters, execution/test-result persistence and Quality Lab read APIs. Failure Intelligence needs diverse report evidence without creating a competing data model or changing existing module behaviour.

## Decision
REL-008 is a derived analysis capability that consumes canonical test-result evidence. External repositories are benchmark sources only. Source-specific formats are handled by adapters at the existing normalisation boundary. The first implementation keeps analysis output separate from the canonical ingestion contract and existing operational database tables.

## Consequences
- Existing report ingestion and Quality Lab remain backward compatible.
- No database migration is required for the initial classifier slice.
- Benchmark assets remain under tests/fixtures or a dedicated benchmark directory and never enter operational user data by default.
- Analysis is explainable and non-destructive: original outcomes and failure evidence are preserved.
- Future persistence of classifications requires a separate ADR and migration proposal backed by demonstrated product requirements.
