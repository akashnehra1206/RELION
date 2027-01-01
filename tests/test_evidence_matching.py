from datetime import UTC, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from relion_api.db.base import Base
from relion_api.db.models import EvidenceArtifact, Execution, Project, TestResultRecord
from relion_api.services.evidence_matching import match_evidence_to_test


def test_evidence_matches_unique_exact_test_path_segment():
    first = TestResultRecord(id=1, name="checkout payment", suite="CheckoutTests")
    second = TestResultRecord(id=2, name="profile update", suite="ProfileTests")
    assert match_evidence_to_test(
        "playwright/test-results/checkout-payment/screenshot.png", [first, second]
    ) == 1


def test_evidence_matching_does_not_use_partial_substrings():
    test = TestResultRecord(id=1, name="login", suite="LoginTests")
    assert match_evidence_to_test("screenshots/login-admin/failure.png", [test]) is None


def test_ambiguous_evidence_remains_unassigned():
    first = TestResultRecord(id=1, name="checkout", suite="CheckoutTests")
    second = TestResultRecord(id=2, name="checkout", suite="CheckoutTests")
    assert match_evidence_to_test("artifacts/checkout/screenshot.png", [first, second]) is None


def test_suite_class_name_is_supported_as_fallback():
    test = TestResultRecord(id=4, name="should submit", suite="com.example.CheckoutTests")
    assert match_evidence_to_test("artifacts/CheckoutTests/trace.zip", [test]) == 4
