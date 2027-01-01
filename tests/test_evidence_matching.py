from relion_api.db.models import TestResultRecord as PersistedTestResult
from relion_api.services.evidence_matching import match_evidence_to_test


def test_evidence_matches_unique_exact_test_path_segment():
    first = PersistedTestResult(id=1, name="checkout payment", suite="CheckoutTests")
    second = PersistedTestResult(id=2, name="profile update", suite="ProfileTests")
    assert match_evidence_to_test(
        "playwright/test-results/checkout-payment/screenshot.png", [first, second]
    ) == 1


def test_evidence_matching_does_not_use_partial_substrings():
    test = PersistedTestResult(id=1, name="login", suite="LoginTests")
    assert match_evidence_to_test("screenshots/login-admin/failure.png", [test]) is None


def test_ambiguous_evidence_remains_unassigned():
    first = PersistedTestResult(id=1, name="checkout", suite="CheckoutTests")
    second = PersistedTestResult(id=2, name="checkout", suite="CheckoutTests")
    assert match_evidence_to_test("artifacts/checkout/screenshot.png", [first, second]) is None


def test_suite_class_name_is_supported_as_fallback():
    test = PersistedTestResult(id=4, name="should submit", suite="com.example.CheckoutTests")
    assert match_evidence_to_test("artifacts/CheckoutTests/trace.zip", [test]) == 4
