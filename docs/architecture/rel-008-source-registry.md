# REL-008 external source registry

Pinned source snapshots and review notes for benchmark discovery. This registry distinguishes repository candidates from files actually acquired into RELION.

| Source | Pinned snapshot | What was verified | Acquisition status | Licence gate |
| --- | --- | --- | --- | --- |
| [Evoveo testreport-forge](https://github.com/evoveotech/testreport-forge) | `b6f95f961ee31e6b753edb630b4efbd61f12274d` | Apache-2.0; authored Cypress and SoapUI JUnit examples; additional TRX, Newman and generic Selenium examples | Two authored JUnit XML examples acquired, hash-pinned and registered | Apache-2.0; retain attribution and licence notice |
| [QA AI Analysis Lab](https://github.com/marioschieder/qa-ai-analysis-lab) | `1c5f8514962c980a62bb529f8e7b9971a40728b9` | MIT; curated JUnit XML history and simplified Playwright JSON sample; README describes an independent demo without proprietary code or client data | Three JUnit XML samples acquired, hash-pinned and registered. Playwright JSON remains pending adapter validation | MIT; retain copyright and permission notice |
| [Python Test Automation Training Projects](https://github.com/Caliquende/python-test-automation-training-projects) | `afe360eed9e72461bbc16581ae0a46c395ea6c1f` | Selenium, Playwright, API Pytest and Newman projects; tracked `reports/` and `test-results/` folders contain only placeholders at this snapshot | No report acquired | No root LICENSE file found at inspected snapshot; do not copy until licensing is clarified |
| [Allure Reports test demo](https://github.com/MonikaKaraszewska/Allure_Reports_test) | `a6cb20966057fee20ce8f52cc765216d86ab4767` | Committed Allure result directory contains only `executor.json` and `testrun.json` at the inspected snapshot | No test-result report acquired | No root LICENSE file found at inspected snapshot; do not copy until licensing is clarified |
| [Allure Framework / Allure 2](https://github.com/allure-framework/allure2) | `bc3d0fce378dd4958d1c095c65245e3d3fac1632` | Official Allure framework source and documentation; repository Apache-2.0 | Reference only, not a raw failure corpus | Review applicable notices before copying individual files |

## Acquired sample inventory

All acquired records below are authored examples, not observed production CI reports. They are pinned to source commits, SHA-256 checked by the benchmark validator, and marked as having passed the source-level sensitive-data review.

| Source | Source path | Format | Test cases | Failures |
| --- | --- | --- | ---: | ---: |
| testreport-forge | `examples/multi-framework/cypress-junit.xml` | JUnit XML | 12 | 2 |
| testreport-forge | `examples/multi-framework/soapui-junit.xml` | JUnit XML | 9 | 1 |
| QA AI Analysis Lab | `samples/current.xml` | JUnit XML | 5 | 2 |
| QA AI Analysis Lab | `samples/history/run-01.xml` | JUnit XML | 5 | 1 |
| QA AI Analysis Lab | `samples/history/run-02.xml` | JUnit XML | 5 | 1 |

The four newly acquired files have individual normalizer tests. The original Cypress sample is also covered by the existing benchmark normalizer test.

## Important distinctions

- These are five source inputs, not five equally large report datasets.
- Four files have now been added beyond the original Cypress sample.
- The QA AI Analysis Lab Playwright JSON sample has not been imported because RELION's current JSON normalizer does not yet implement the native Playwright JSON structure. It remains a parser-adapter candidate.
- The training repository's report directories are empty placeholders at the inspected pinned snapshot. Its workflows may be reviewed for public artifacts separately, but transient workflow artifacts need pinned provenance and a licence/privacy review before acquisition.
- The Allure demo's inspected result directory does not contain test result JSON records. Its generated report assets are not being copied.
- The official Allure repository is a format/tooling reference, not evidence of a large report corpus.
- Do not treat generated examples or seeded data as real production CI evidence.

## Acquisition record fields

Each acquired file records:
- `source_id`, `repository_url`, `commit_sha`, `path`
- `content_sha256`, `format`, `framework`
- `source_kind`: observed_ci | authored_example | synthetic
- `licence_review_status`, `sensitive_data_review_status`
- `label_status`: unlabelled | machine_suggested | human_reviewed
- `primary_category` only when supported by evidence and reviewed
- `partition`: train | validation | holdout

No acquisition job should ingest files whose licence or sensitive-data review is unresolved.
