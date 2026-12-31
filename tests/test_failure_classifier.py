import json
from pathlib import Path

from relion_api.contracts.report import TestResult as CanonicalTestResult, TestStatus
from relion_api.services.failure_classifier import classify_failure


def test_synthetic_failure_corpus_classifies_expected_categories():
    corpus_path = (
        Path(__file__).parent
        / "fixtures"
        / "failure_intelligence"
        / "failure_corpus.json"
    )
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))

    for case in corpus["reports"]:
        source = case["tests"][0]
        result = CanonicalTestResult(
            name=source["name"],
            status=TestStatus(source["status"]),
            error_message=source.get("error_message"),
            stack_trace=source.get("stack_trace"),
        )
        classification = classify_failure(result)
        if case["expected_category"] is None:
            assert classification is None, case["case_id"]
        else:
            assert classification is not None, case["case_id"]
            assert classification.primary_category == case["expected_category"], (
                case["case_id"],
                classification.to_dict(),
            )
            assert 0 <= classification.confidence <= 1
            assert classification.rule_id
            assert classification.explanation
            assert classification.evidence_field


def test_generic_timeout_is_not_assumed_to_be_network_root_cause():
    result = CanonicalTestResult(
        name="wait for operation",
        status=TestStatus.FAILED,
        error_message="Operation timed out",
    )
    classification = classify_failure(result)
    assert classification is not None
    assert classification.primary_category == "unknown"


def test_classifier_does_not_change_original_test_result():
    result = CanonicalTestResult(
        name="login",
        status=TestStatus.FAILED,
        error_message="HTTP 401 Unauthorized: access token expired",
    )
    original_message = result.error_message
    classification = classify_failure(result)
    assert classification is not None
    assert result.status == TestStatus.FAILED
    assert result.error_message == original_message


def test_selenium_economist_heading_mismatch_is_classified_as_assertion():
    result = CanonicalTestResult(
        name="validateEconomistJobsJourney",
        suite="economist.EconomistRegressionTest",
        status=TestStatus.FAILED,
        error_message="Expected Logon but found Sign in or create an account",
        stack_trace="org.junit.ComparisonFailure: expected Logon",
    )

    classification = classify_failure(result)

    assert classification is not None
    assert classification.primary_category == "assertion"
    assert classification.rule_id == "ASSERT"
    assert classification.confidence == 0.82
    assert classification.evidence_field == "stack_trace"
    assert result.status == TestStatus.FAILED
