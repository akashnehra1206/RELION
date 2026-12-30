# REL-009 Failure Trends and Flakiness Intelligence

## Objective
Turn the execution history already collected by RELION into reliable time-series signals and evidence-backed flaky-test candidates. REL-009 is an analytics layer over canonical executions and test results, not a new ingestion pipeline.

## Product outcomes
1. Show daily execution and test outcome trends for a selected project, framework, branch and date window.
2. Show pass-rate and failure-rate movement without hiding skipped or unknown outcomes.
3. Identify tests that have both passed and failed across distinct executions.
4. Explain every flaky candidate with observation count, pass/fail counts, failure rate, transition count, frameworks, projects and first/last seen timestamps.
5. Keep candidate status explicit. RELION must not label a test definitively flaky from a small or ambiguous sample.

## Data and identity rules
- Read only persisted `Execution` and `TestResultRecord` rows.
- Keep `ReportEnvelope` and `TestResult` unchanged.
- Test identity is scoped by project and uses, in order: non-empty `external_test_id`; otherwise normalized `suite + name`; otherwise normalized `name`.
- Do not merge test identities across projects. Framework is an observation attribute, not part of identity, so the same logical test can be tracked across frameworks when its stable identity matches.
- One test result row in one execution is one observation. Repeated duplicate rows in the same execution must not inflate the observation count for a test identity; select the latest persisted row by ID deterministically and document this limitation.
- Only passed and failed observations contribute to pass/fail rates and flakiness. Skipped and unknown remain visible in trend totals but do not enter the rate denominator.

## Flakiness candidate policy v1
- Minimum evidence: 5 distinct execution observations for the same identity.
- Candidate must have at least 2 passed and 2 failed observations.
- Candidate must have at least 2 outcome transitions in chronological order.
- Candidate failure rate is failed / (passed + failed). Candidate band is 20% through 80%, inclusive.
- These are candidate heuristics, not a universal definition. Return the exact thresholds in the API response so the UI can explain them.
- Sort candidates by observation count descending, then transitions descending, then failure rate distance from 50% ascending, then stable identity.
- Do not auto-quarantine, retry, change CI status, or create issues.

## Trend definitions
For each calendar day in the selected window, return execution count, total tests, passed, failed, skipped and unknown. Also return pass rate = passed / (passed + failed) * 100 and failure rate = failed / (passed + failed) * 100. Return null when the denominator is zero.
- Trend buckets use `Execution.created_at` in UTC.
- Keep days with only skipped/unknown results; their rates are null.
- Sort buckets ascending by date.

## API
Add `GET /api/v1/quality-lab/failure-trends` with the same project, framework, branch, date_from and date_to filters used by Quality Lab. Add bounded `limit` for flaky candidates.
Response sections:
- `filters`
- `trend` (daily buckets and overall totals)
- `flakiness_policy`
- `flaky_candidates` (count, items and limit)

No database migration is required.

## UI
Add a Failure Trends and Flakiness section to Quality Lab:
- daily pass/fail trend;
- trend totals and current window rates;
- flaky candidate table;
- expandable candidate evidence including per-run outcomes and first/last seen.
- Clearly label results as candidates and show the minimum evidence threshold.

## Acceptance criteria
- Trend totals reconcile with the selected execution set.
- Pass/failure rates exclude skipped and unknown outcomes.
- Date filtering includes both calendar dates and rejects reversed ranges through existing filter validation.
- Flakiness uses distinct execution observations and deterministic test identity.
- A test with fewer than five observations is never a candidate.
- A test with only pass or only fail outcomes is never a candidate.
- A candidate requires at least two outcome transitions and both pass/fail evidence.
- Same test identity across different projects never combines.
- Empty data returns stable empty structures and null rates.
- No source evidence is mutated and no database schema migration is introduced.

## Current implementation notes\n- The deterministic service and API response expose the exact policy thresholds and per-execution history.\n- The first UI slice uses Streamlit native line charts and a candidate evidence table.\n- Trend calculations are performed in application memory after applying the existing execution filters; performance must be measured before widening the default analysis window.\n\n## Implementation sequence
1. Add this architecture and decision record.
2. Implement pure deterministic trend and flakiness aggregation service.
3. Add service tests covering thresholds, identity, transitions, rate calculations, duplicates and empty data.
4. Add the filtered API endpoint and API tests.
5. Add the Streamlit visualisation and validate the full CI suite.
6. Review output semantics and performance against realistic execution volumes before considering persistence or more advanced statistical models.

## Explicitly deferred
- Statistical confidence intervals and Bayesian flakiness scoring.
- Commit-level regression attribution where test identity/history is incomplete.
- Test quarantine or automatic retries.
- Persisted derived analytics tables and schema migrations.
- LLM-generated root-cause or remediation claims.
