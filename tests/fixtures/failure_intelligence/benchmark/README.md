# REL-008 benchmark intake

This directory holds reviewed benchmark artifacts only. Do not put downloaded files here until their source commit, licence and sensitive-data checks have been reviewed.

## Current contents

- `samples/forge/cypress-junit.xml`: one authored JUnit XML example from Evoveo's `testreport-forge`, pinned to commit `b6f95f961ee31e6b753edb630b4efbd61f12274d`.
- `manifest.json`: source path, local path, SHA-256, format, framework, source kind, licence review and partition metadata.

The sample contains passed, failed and skipped test cases, nested suites, failure messages, stack traces and framework properties. It is an authored example, not observed production CI data. It is intentionally unlabelled at artifact level because it contains more than one failure scenario.

## Add another sample

1. Fetch the file from a pinned repository commit.
2. Confirm the repository and file licence permit the intended use. Retain required notices.
3. Scan for credentials, personal data, private hostnames and internal URLs. Remove or reject sensitive content; do not silently rewrite failure evidence.
4. Place the approved file under `samples/<source_id>/`.
5. Calculate SHA-256 and add a record to `manifest.json`.
6. Set `licence_review_status` and `sensitive_data_review_status` to `approved` only after review.
7. Keep `source_kind` accurate: `observed_ci`, `authored_example` or `synthetic`.
8. Use `human_reviewed` only when a person has reviewed the failure category against the evidence.

## Validate

From the repository root:

```bash
python scripts/validate_failure_benchmark.py
```

The validator checks:
- required provenance and classification metadata;
- source licence and per-record approval gates;
- local path containment;
- SHA-256 integrity;
- JSON/XML parseability;
- obvious credential patterns;
- allowed source kind, label status, partition and taxonomy values;
- duplicate source/commit/path entries.

Exit codes: `0` passed, `1` validation issues, `2` missing or unreadable manifest.

This is a conservative first-pass scanner, not a substitute for human privacy/security review. It does not download files or grant licences.
