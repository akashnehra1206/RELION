# ADR-0004: REL-009 derived failure trends and flakiness

- Status: Accepted for REL-009 implementation
- Date: 2026-12-30

## Context
RELION now stores canonical executions and test results and exposes a Quality Lab overview and recurring failure clusters. Teams also need to understand how outcomes move over time and which tests repeatedly alternate between passing and failing.

## Decision
Implement REL-009 as deterministic, read-only analytics over persisted `Execution` and `TestResultRecord` data.

- Keep canonical report contracts and ingestion unchanged.
- Calculate daily trend buckets from execution summaries using UTC `created_at`.
- Calculate pass and failure rates using passed + failed as the denominator. Skipped and unknown remain in counts but not in rates.
- Identify flaky-test candidates using project-scoped stable test identity and distinct execution observations.
- Require at least five observations, two passes, two failures, two outcome transitions and a 20%-80% failure rate.
- Return policy thresholds and per-execution evidence with every candidate.
- Do not persist derived analytics or introduce a database migration in this slice.
- Do not automatically quarantine tests, retry runs, alter CI outcomes or claim confirmed root causes.

## Consequences
The first implementation is explainable, testable and requires no schema change. Candidate detection is intentionally conservative and may miss intermittent tests with low observation counts or inconsistent identity metadata. The API and UI must call these results candidates, not definitive flaky labels. Larger datasets may later justify SQL-side aggregation or a persisted analytics layer, but only after profiling demonstrates a need.
