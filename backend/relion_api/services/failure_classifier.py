"""Deterministic, explainable v1 failure classifier.

This classifier proposes a category from explicit failure evidence. It does not
claim a confirmed root cause and never changes the original test result.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from relion_api.contracts.report import TestResult, TestStatus

CLASSIFIER_VERSION = "1.0.0"


@dataclass(frozen=True)
class FailureClassification:
    primary_category: str
    confidence: float
    rule_id: str
    evidence_field: str
    evidence_text: str
    explanation: str
    classifier_version: str = CLASSIFIER_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# Rules are ordered from more specific signals to broad assertion fallbacks.
_RULES: tuple[tuple[str, str, float, str, tuple[str, ...]], ...] = (
    ("authentication", "AUTH", 0.96, "Authentication or authorisation evidence was found.",
     (r"\b401\b", r"\b403\b", r"unauthori[sz]ed", r"forbidden", r"expired (?:access )?token",
      r"invalid credentials", r"authentication(?:exception| failed| error)")),
    ("performance", "PERF", 0.96, "An explicit response-time or latency threshold was exceeded.",
     (r"(?:response|latency|execution|load) time.{0,40}(?:exceed|over|greater|above)",
      r"(?:exceed|over|greater than|above).{0,40}\b\d+\s?ms\b",
      r"performance threshold exceeded",
      r"expected.{0,50}(?:response|latency|load).{0,30}(?:under|below|less than).{0,40}(?:received|got|was)")),
    ("locator_ui", "UI-LOCATOR", 0.95, "UI locator or element-interaction evidence was found.",
     (r"locator.{0,40}(?:not found|unable to find|timed out|strict mode violation)",
      r"(?:element|selector).{0,40}(?:not found|not visible|not interactable)",
      r"stale element reference", r"element is not attached to the dom",
      r"element click intercepted", r"no such element")),
    ("test_data", "DATA", 0.93, "The failure explicitly identifies missing or invalid test data.",
     (r"(?:missing|no|unable to find).{0,40}(?:fixture|test data|test record|customer record)",
      r"fixture.{0,40}(?:missing|not found)", r"duplicate (?:record|data|key)",
      r"invalid test data")),
    ("environment", "ENV", 0.93, "Browser, driver, dependency or execution-environment evidence was found.",
     (r"(?:chrome|browser|edge|firefox)driver.{0,50}(?:version|mismatch|supports)",
      r"sessionnotcreatedexception", r"missing (?:dependency|executable|browser)",
      r"service unavailable in test environment", r"configuration error")),
    ("test_script", "SCRIPT", 0.91, "The evidence points to an exception in test automation code.",
     (r"cannot read properties of (?:undefined|null)", r"null reference",
      r"nullpointerexception", r"\btypeerror\b", r"\bnameerror\b",
      r"\bindexerror\b", r"exception in (?:test|fixture|hook)")),
    ("network_api", "NETWORK", 0.91, "Network transport or API service failure evidence was found.",
     (r"\bhttp\s*5\d\d\b", r"\b(?:500|502|503|504)\s+(?:internal server error|bad gateway|service unavailable|gateway timeout)",
      r"(?:received|returned|status(?: code)?\s*[:=]?)\s*5\d\d",
      r"connection (?:timed out|refused|reset)", r"sockettimeout", r"socket error",
      r"dns(?: lookup)? failure", r"network is unreachable", r"read timed out")),
    ("application_defect", "APP", 0.90, "A business-result or application-output mismatch was found.",
     (r"expected (?:total|price|balance|quantity|order total|discount).{0,80}(?:received|but got|but was)",
      r"(?:wrong|incorrect) (?:total|price|balance|quantity|status|calculation)",
      r"business rule.{0,30}(?:violat|incorrect|failed)")),
    ("assertion", "ASSERT", 0.82, "An expected-versus-actual assertion mismatch was found.",
     (r"expected.{0,100}(?:but (?:was|got)|received|actual)",
      r"assertionerror", r"comparisonfailure", r"assertion failed")),
)


def _evidence(test: TestResult) -> tuple[str, str]:
    if test.error_message:
        return "error_message", test.error_message
    if test.stack_trace:
        return "stack_trace", test.stack_trace
    return "error_message", ""


def classify_failure(test: TestResult) -> FailureClassification | None:
    """Return a classification for failed tests; return None for other statuses."""
    if test.status != TestStatus.FAILED:
        return None

    fields = (
        ("error_message", test.error_message or ""),
        ("stack_trace", test.stack_trace or ""),
    )
    combined = "\n".join(value for _, value in fields).lower()
    if not combined.strip():
        return FailureClassification(
            primary_category="unknown",
            confidence=0.20,
            rule_id="UNKNOWN-EMPTY",
            evidence_field="none",
            evidence_text="",
            explanation="No failure message or stack trace was supplied.",
        )

    for category, rule_id, confidence, explanation, patterns in _RULES:
        for pattern in patterns:
            match = re.search(pattern, combined, flags=re.IGNORECASE)
            if match:
                matched = match.group(0)
                evidence_field = next(
                    (field for field, value in fields if matched.lower() in value.lower()),
                    "error_message",
                )
                return FailureClassification(
                    primary_category=category,
                    confidence=confidence,
                    rule_id=rule_id,
                    evidence_field=evidence_field,
                    evidence_text=matched,
                    explanation=explanation,
                )

    return FailureClassification(
        primary_category="unknown",
        confidence=0.25,
        rule_id="UNKNOWN-NO-RULE",
        evidence_field="error_message" if test.error_message else "stack_trace",
        evidence_text=(test.error_message or test.stack_trace or "")[:240],
        explanation="Failure evidence was present, but no v1 rule matched it.",
    )
