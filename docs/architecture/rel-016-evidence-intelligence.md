# REL-016 Evidence Intelligence

## Goal
Give each failed test a trustworthy investigation context by combining its original failure, deterministic classification, execution metadata and associated evidence.

## Design
- Preserve original evidence archive paths in `evidence_artifacts.source_path`.
- Match evidence using exact normalised path segments that equal a test name or suite class name.
- Prefer explicit `test_result_id` associations.
- Infer an association only when the strongest match identifies exactly one test.
- Keep unmatched or ambiguous evidence at execution level. Never force an association.
- Reuse the existing deterministic failure classifier. A category is a suggestion, not a confirmed root cause.
- Preserve test status, error message and stack trace unchanged.

## API
`GET /api/v1/executions/{execution_id}/failure-context` returns failed tests, classification details, matched evidence, execution metadata and unmatched evidence.

## UI
Quality Lab displays a Failure Investigation panel with category, confidence, explanation, matching evidence and unmatched-evidence count. Existing evidence previews and downloads remain available.

## Validation
Cover exact matching, partial-substring rejection, ambiguous matches, suite fallback, archive path persistence, API classification, explicit/inferred associations and unmatched evidence.

## Out of scope
LLM root-cause claims, auto-fixing tests, changing CI outcomes, issue creation, and automatic test quarantine.
