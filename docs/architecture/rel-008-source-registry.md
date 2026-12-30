# REL-008 external source registry

Pinned source snapshots and review notes for benchmark discovery. This registry is not a claim that all source files have been imported or approved for redistribution.

| Source | Pinned snapshot | What was verified | Intended use | Licence gate |
| --- | --- | --- | --- | --- |
| [Evoveo testreport-forge](https://github.com/evoveotech/testreport-forge) | `b6f95f961ee31e6b753edb630b4efbd61f12274d` | Apache-2.0 repository; multi-format JUnit XML, TRX, Newman JSON and generic Selenium JSON examples; sizeable `test-ci-data/` tree with XML/TRX artifacts | One authored Cypress/JUnit XML example is now acquired, hash-pinned and registered; broader test-ci-data corpus remains pending | Apache-2.0; retain notices and verify each selected artifact's provenance |
| [QA AI Analysis Lab](https://github.com/marioschieder/qa-ai-analysis-lab) | `1c5f8514962c980a62bb529f8e7b9971a40728b9` | MIT licence; JUnit XML, Playwright JSON and historical run samples; includes deterministic classification examples | Parser and analysis benchmark reference; sample formats | MIT; retain copyright and permission notice |
| [Python Test Automation Training Projects](https://github.com/Caliquende/python-test-automation-training-projects) | `afe360eed9e72461bbc16581ae0a46c395ea6c1f` | Selenium, Playwright, API Pytest and Newman projects; CI artifact descriptions include JUnit XML, traces and screenshots | Discover reproducible failure scenarios and CI artifact shapes | No repository LICENSE file found at inspected root; do not copy code or reports until licensing is clarified |
| [Allure Reports test demo](https://github.com/MonikaKaraszewska/Allure_Reports_test) | `a6cb20966057fee20ce8f52cc765216d86ab4767` | Committed Allure result JSON, container JSON, report widgets and generated report folders; observed sample includes test status, labels, timing and attachment references | Allure schema and metadata coverage; limited sample corpus | No repository LICENSE file found at inspected root; inspect only, do not copy files until licensing is clarified |
| [Allure Framework / Allure 2](https://github.com/allure-framework/allure2) | `bc3d0fce378dd4958d1c095c65245e3d3fac1632` | Official report project and source tree; repository contains a LICENSE and framework documentation | Format/schema and ecosystem reference, not a raw failure corpus | Verify applicable licence notice before copying any fixture; prefer reference-only use |

## Acquisition progress\n- Acquired one authored example from testreport-forge at the pinned commit. It is stored under `tests/fixtures/failure_intelligence/benchmark/samples/forge/` and recorded in `benchmark/manifest.json`.\n- The sample contains 12 test cases, including two failures and one skipped case. It is not observed production CI data and is not yet root-cause labelled.\n- A test now exercises this sample through RELION's existing JUnit XML normalizer.\n- No files have been copied from the sources whose licence status remains unresolved.\n\n## Important distinctions
- These are five source inputs, not five equally large report datasets.
- testreport-forge is currently the strongest direct artifact candidate.
- QA AI Analysis Lab has useful small, curated samples and implementation references.
- The training repository documents CI artifacts but its tracked `reports/` and `test-results/` directories are empty placeholders in the inspected tree. Its workflows may be queried for public artifacts separately; workflow artifacts are transient and must be pinned and provenance-recorded if acquired.
- The Allure demo contains real committed Allure result-format files, but the inspected sample result was passed, not failed. Additional result JSON files must be reviewed before failure coverage can be claimed.
- The official Allure repository is a format/tooling reference, not evidence of a large report corpus.
- Do not treat generated examples or seeded data as real production CI evidence.

## Acquisition record fields
Each future acquired file must have:
- `source_id`, `repository_url`, `commit_sha`, `path`
- `content_sha256`, `format`, `framework`
- `source_kind`: observed_ci | authored_example | synthetic
- `licence_id`, `licence_review_status`
- `sensitive_data_review_status`
- `label_status`: unlabelled | machine_suggested | human_reviewed
- `primary_category` only when supported by evidence and reviewed
- `partition`: train | validation | holdout

No acquisition job should ingest files whose licence or sensitive-data review is unresolved.
