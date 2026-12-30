# REL-008 Failure Intelligence foundation

## Status
Architecture and benchmark foundation. This document extends the existing RELION architecture; it does not replace the canonical report pipeline.

## Non-negotiable boundaries
- Keep Streamlit as the product UI and FastAPI as the API.
- Keep MySQL, SQLAlchemy/Alembic and Pydantic as the persistence and contract foundation.
- Keep `ReportEnvelope` and `TestResult` as the canonical ingestion boundary.
- Do not add an external reporting product as a runtime dependency.
- Do not alter REL-007 Quality Lab behaviour or its API contract to deliver REL-008.
- Do not introduce a parallel ingestion or execution schema for benchmark data.
- External benchmark records must not be mixed into a user's operational project data by default.
- Preserve source URL, source commit, file path, file hash, licence status and label provenance for every imported sample.

## Existing integration point
The current processing path remains:

`source adapter -> safe parsing -> framework adapter -> ReportEnvelope -> deduplication -> persistence -> intelligence modules`

REL-008 consumes the canonical execution and test-result evidence after normalisation. It does not own raw report ingestion. New report formats, if required, should be added as isolated adapters to the existing normalizer.

## Module boundary
REL-008 is a backend service boundary with a thin API route and a Streamlit view.

- `failure_intelligence/` service code: deterministic feature extraction, category rules, evidence references, confidence and explanation.
- Existing `ReportEnvelope` / `TestResult`: input contract.
- Existing execution and test-result persistence: operational evidence.
- Benchmark registry and benchmark samples: development/evaluation assets only, outside production tables.
- Streamlit: display categories, evidence, confidence, clusters and recommended next checks.

The service returns an analysis result; it does not mutate the original test status, error message or stack trace.

## Failure taxonomy v1
Use one primary category per failed test, plus optional secondary signals.

| Category | Typical evidence |
| --- | --- |
| application_defect | incorrect application behaviour, wrong business result, server-side defect |
| locator_ui | locator not found, stale element, visibility or interaction failure |
| network_api | HTTP error, DNS, socket, connection or service timeout |
| environment | browser/driver mismatch, unavailable dependency, configuration or infrastructure issue |
| test_script | exception in test code, null reference, malformed test logic |
| test_data | missing, invalid, duplicate or inconsistent test data |
| performance | response or execution exceeds a stated performance threshold |
| authentication | expired/invalid token, unauthorised or forbidden response |
| assertion | explicit expected-versus-actual assertion mismatch without stronger evidence |
| unknown | insufficient or conflicting evidence |

Classification must be evidence-led. A timeout alone is not enough to assert whether the cause is application, network or environment. Preserve an unknown or low-confidence result when evidence is weak.

## Analysis result contract (internal v1)
The analysis result is separate from the ingestion contract:
- `test_result_id` or stable test fingerprint
- `primary_category`
- `secondary_signals[]`
- `confidence` in [0, 1]
- `evidence[]` with source field and matched text/rule
- `explanation`
- `classifier_version`
- `review_status` (unreviewed, confirmed, corrected)

Do not add these fields to `ReportEnvelope` in the first slice. Keep the result as a derived analysis object until persistence requirements are proven.

## Benchmark data policy
1. Keep source records immutable and read-only.
2. Pin every source to a commit SHA and retain the exact file path.
3. Record the repository licence and per-file restrictions before copying.
4. Do not copy repositories with no clear licence into RELION. They may be inspected for format discovery only.
5. Separate genuine observed CI output, authored examples and synthetic records. Never label generated examples as production data.
6. Human-review category labels. Source report status is not itself a root-cause label.
7. Deduplicate by source repository, commit, path and content SHA-256.
8. Keep train, validation and holdout partitions separated by source repository where possible to reduce leakage.
9. Strip credentials, personal data, hostnames and internal URLs before any sample is committed.
10. Do not store full HTML reports, screenshots, videos or traces unless a later requirement justifies them and their licence permits it.

## Benchmark acceptance gates
A record is eligible only when:
- format is parseable or explicitly marked unsupported;
- provenance and content hash are present;
- licence status is approved for the intended use;
- sensitive data scan passes;
- source kind is labelled (observed, authored example, synthetic);
- test outcome and failure evidence are retained without rewriting;
- root-cause label is either human-reviewed or explicitly marked unlabelled.

## Implementation sequence
1. Lock the source registry and licence decisions.
2. Build a read-only acquisition/validation utility that writes benchmark assets only.
3. Add format adapters only where the current normalizer does not already support the format.
4. Convert eligible samples through the existing normalizer and report contract.
5. Build deterministic explainable classification rules and unit tests.
6. Evaluate on a source-separated holdout set; report per-class precision/recall and confusion matrix.
7. Add API and UI only after service output and evaluation are stable.

## Out of scope for the foundation
- LLM-based root-cause claims.
- Automatic Jira/GitHub issue creation.
- Auto-quarantining tests or changing CI outcomes.
- Schema migration or new production tables.
- Replacement of existing ingestion adapters.
- Changes to main branch, deployment or PR merge state.
