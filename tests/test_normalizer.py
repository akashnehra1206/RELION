from relion_api.services.normalizer import normalize_junit_xml, normalize_json_report
from relion_api.contracts.report import TestStatus

def test_junit_preserves_failed_test():
    xml = b'''<testsuite name="sample" tests="2" failures="1" skipped="0"><testcase classname="A" name="passes" time="0.2"/><testcase classname="A" name="fails" time="0.4"><failure message="expected title mismatch">AssertionError: title mismatch</failure></testcase></testsuite>'''
    report = normalize_junit_xml(xml, "results.xml")
    assert report.summary.total == 2
    assert report.summary.passed == 1
    assert report.summary.failed == 1
    assert report.tests[1].status == TestStatus.FAILED
    assert "title mismatch" in report.tests[1].stack_trace

def test_mochawesome_json_shape():
    payload = {"stats": {"tests": 1, "passes": 1, "failures": 0, "pending": 0, "duration": 125, "start": "2024-02-20T11:59:39.787Z"}, "results": [{"suites": ["sample"], "tests": [{"title": "works", "attempts": [{"state": "passed", "duration": 125}]}]}]}
    report = normalize_json_report(payload, "mochawesome.json")
    assert report.framework == "cypress"
    assert report.summary.passed == 1
    assert report.tests[0].status == TestStatus.PASSED
