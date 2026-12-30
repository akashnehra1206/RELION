from relion_api.contracts.report import TestStatus
from relion_api.services.normalizer import normalize_json_report, normalize_junit_xml


def test_junit_preserves_failed_test():
    xml = b'''<testsuite name="sample" tests="2" failures="1" skipped="0"><testcase classname="A" name="passes" time="0.2"/><testcase classname="A" name="fails" time="0.4"><failure message="expected title mismatch">AssertionError: title mismatch</failure></testcase></testsuite>'''
    report = normalize_junit_xml(xml, "results.xml")
    assert report.summary.total == 2
    assert report.summary.passed == 1
    assert report.summary.failed == 1
    assert report.tests[1].status == TestStatus.FAILED
    assert "title mismatch" in report.tests[1].stack_trace


def test_mochawesome_nested_suite_is_flattened():
    payload = {
        "stats": {
            "tests": 1, "passes": 1, "failures": 0, "pending": 0,
            "duration": 31272, "start": "2024-02-20T11:59:39.787Z",
            "end": "2024-02-20T12:00:11.059Z",
        },
        "results": [{
            "title": "",
            "file": r"cypress\e2e\BackendTesting\TestLoginPage.cy.js",
            "tests": [],
            "suites": [{
                "title": "Test Login Page functionality",
                "tests": [{
                    "title": "Trying Login with invalid credentials and verify",
                    "fullTitle": "Test Login Page functionality Trying Login with invalid credentials and verify",
                    "duration": 21579,
                    "state": "passed",
                    "uuid": "55bf8024-7a18-4bc1-8a5d-2d0bb75505af",
                    "err": {},
                }],
                "suites": [],
            }],
        }],
    }
    report = normalize_json_report(payload, "mochawesome.json")
    assert report.framework == "cypress"
    assert report.summary.total == 1
    assert report.summary.passed == 1
    assert len(report.tests) == 1
    assert report.tests[0].name == "Test Login Page functionality Trying Login with invalid credentials and verify"
    assert report.tests[0].duration_ms == 21579


def test_relion_playwright_json_maps_duration_and_failure_evidence():
    payload = {
        "schema_version": "1.0",
        "project": "sample/playwright",
        "framework": "playwright",
        "execution_id": "run-123",
        "run_attempt": 2,
        "branch": "main",
        "commit": "abc123",
        "run_url": "https://github.com/sample/playwright/actions/runs/123",
        "generated_at": "2026-12-30T07:57:28.396616+00:00",
        "summary": {"total": 1, "passed": 0, "failed": 1, "skipped": 0},
        "tests": [{
            "name": "checkout flow",
            "suite": "checkout.spec.ts",
            "status": "failed",
            "duration_seconds": 1.234,
            "failure_message": "assertion mismatch",
            "failure_detail": "stack trace here",
            "attachments": [{"name": "trace", "path": "trace.zip"}],
            "retry": 1,
        }],
        "raw_report_file": "test-results/playwright-raw.json",
    }
    report = normalize_json_report(payload, "relion-results.json")
    assert report.framework == "playwright"
    assert report.tests[0].duration_ms == 1234
    assert report.tests[0].error_message == "assertion mismatch"
    assert report.tests[0].stack_trace == "stack trace here"
    assert report.metadata["run_attempt"] == 2
    assert report.metadata["test_metadata"][0]["attachments"][0]["name"] == "trace"


def test_relion_selenium_json_preserves_failed_execution():
    payload = {
        "schema_version": "1.0",
        "project": "sample/selenium",
        "framework": "selenium",
        "execution_id": "run-456",
        "branch": "master",
        "commit": "def456",
        "summary": {"total": 1, "passed": 0, "failed": 1, "skipped": 0},
        "tests": [{
            "name": "validateEconomistJobsJourney",
            "suite": "economist.EconomistRegressionTest",
            "duration_seconds": 11.618,
            "status": "failed",
            "failure_message": "expected title mismatch",
            "failure_detail": "org.junit.ComparisonFailure: title mismatch",
        }],
    }
    report = normalize_json_report(payload, "relion-results.json")
    assert report.summary.failed == 1
    assert report.tests[0].status == TestStatus.FAILED
    assert report.tests[0].duration_ms == 11618
    assert report.tests[0].error_message == "expected title mismatch"
    assert "ComparisonFailure" in report.tests[0].stack_trace
