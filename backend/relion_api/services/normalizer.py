import hashlib
from datetime import datetime, timezone
from typing import Any

from defusedxml import ElementTree as ET

from relion_api.contracts.report import (
    ExecutionSummary,
    ReportEnvelope,
    SourceType,
    TestResult,
    TestStatus,
)


def _stable_id(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:24]


def _parse_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def _status(value: Any) -> TestStatus:
    state = str(value or "unknown").lower()
    return {
        "passed": TestStatus.PASSED,
        "pass": TestStatus.PASSED,
        "expected": TestStatus.PASSED,
        "failed": TestStatus.FAILED,
        "failure": TestStatus.FAILED,
        "timedout": TestStatus.FAILED,
        "timed_out": TestStatus.FAILED,
        "interrupted": TestStatus.FAILED,
        "pending": TestStatus.SKIPPED,
        "skipped": TestStatus.SKIPPED,
        "skip": TestStatus.SKIPPED,
    }.get(state, TestStatus.UNKNOWN)


def _normalise_envelope_json(payload: dict, filename: str) -> ReportEnvelope:
    summary_data = payload.get("summary") or {}
    tests: list[TestResult] = []
    test_metadata: list[dict] = []
    for item in payload.get("tests") or []:
        seconds = item.get("duration_seconds")
        duration_ms = item.get("duration_ms")
        if duration_ms is None and seconds is not None:
            duration_ms = round(float(seconds) * 1000)
        error_message = item.get("error_message") or item.get("failure_message")
        stack_trace = item.get("stack_trace") or item.get("failure_detail")
        tests.append(
            TestResult(
                name=item.get("name") or item.get("title") or "Unnamed test",
                suite=item.get("suite"),
                status=_status(item.get("status")),
                duration_ms=duration_ms,
                error_message=error_message,
                stack_trace=stack_trace,
                external_test_id=item.get("external_test_id") or item.get("id"),
            )
        )
        extras = {
            key: item[key]
            for key in ("project", "retry", "retries", "attachments", "annotations", "tags")
            if key in item
        }
        if extras:
            test_metadata.append({"name": tests[-1].name, **extras})

    summary = ExecutionSummary(
        total=int(summary_data.get("total", len(tests))),
        passed=int(summary_data.get("passed", sum(t.status == TestStatus.PASSED for t in tests))),
        failed=int(summary_data.get("failed", sum(t.status == TestStatus.FAILED for t in tests))),
        skipped=int(summary_data.get("skipped", sum(t.status == TestStatus.SKIPPED for t in tests))),
        unknown=int(summary_data.get("unknown", sum(t.status == TestStatus.UNKNOWN for t in tests))),
    )
    metadata = dict(payload.get("metadata") or {})
    for key in ("run_attempt", "raw_report_file"):
        if key in payload:
            metadata[key] = payload[key]
    if test_metadata:
        metadata["test_metadata"] = test_metadata

    data = {
        "schema_version": payload.get("schema_version", "1.0"),
        "project": payload.get("project") or "unassigned",
        "framework": payload.get("framework") or "unknown",
        "execution_id": str(payload["execution_id"]),
        "source_type": payload.get("source_type", SourceType.MANUAL_UPLOAD),
        "generated_at": _parse_datetime(payload.get("generated_at")) or datetime.now(timezone.utc),
        "started_at": _parse_datetime(payload.get("started_at")),
        "duration_ms": payload.get("duration_ms"),
        "branch": payload.get("branch"),
        "commit": payload.get("commit"),
        "run_url": payload.get("run_url"),
        "source_reference": payload.get("source_reference"),
        "original_filename": payload.get("original_filename") or filename,
        "summary": summary,
        "tests": tests,
        "metadata": metadata,
    }
    return ReportEnvelope.model_validate(data)


def _walk_mochawesome_suites(suites: list[dict], parent: tuple[str, ...] = ()):
    for suite in suites:
        title = suite.get("title") or ""
        path = parent + ((title,) if title else ())
        suite_name = " / ".join(path) or suite.get("file") or "unnamed-suite"
        for test in suite.get("tests") or []:
            attempts = test.get("attempts") or [test]
            for attempt in attempts:
                state = attempt.get("state") or (
                    "failed" if attempt.get("fail") else
                    "skipped" if attempt.get("pending") or attempt.get("skipped") else
                    "passed" if attempt.get("pass") else "unknown"
                )
                error = attempt.get("error") or attempt.get("err") or {}
                if isinstance(error, dict):
                    message = error.get("message") or None
                    stack = error.get("stack") or None
                else:
                    message, stack = str(error) or None, None
                duration = attempt.get("duration")
                yield TestResult(
                    name=test.get("fullTitle") or test.get("title") or "Unnamed test",
                    suite=suite_name,
                    status=_status(state),
                    duration_ms=int(duration) if duration is not None else None,
                    error_message=message,
                    stack_trace=stack,
                    external_test_id=test.get("uuid"),
                )
        yield from _walk_mochawesome_suites(suite.get("suites") or [], path)


def normalize_json_report(payload: dict, filename: str) -> ReportEnvelope:
    if "summary" in payload and "tests" in payload and "execution_id" in payload:
        return _normalise_envelope_json(payload, filename)

    stats = payload.get("stats", {}) or {}
    results = payload.get("results", []) or []
    tests: list[TestResult] = []
    for result in results:
        root_title = result.get("title") or result.get("file") or result.get("fullFile") or ""
        root_path = (root_title,) if root_title else ()
        for test in result.get("tests") or []:
            attempts = test.get("attempts") or [test]
            for attempt in attempts:
                error = attempt.get("error") or attempt.get("err") or {}
                if isinstance(error, dict):
                    message = error.get("message") or None
                    stack = error.get("stack") or None
                else:
                    message, stack = str(error) or None, None
                duration = attempt.get("duration")
                tests.append(TestResult(
                    name=test.get("fullTitle") or test.get("title") or "Unnamed test",
                    suite=" / ".join(root_path) or "unnamed-suite",
                    status=_status(attempt.get("state") or (
                        "failed" if attempt.get("fail") else
                        "skipped" if attempt.get("pending") or attempt.get("skipped") else
                        "passed" if attempt.get("pass") else "unknown"
                    )),
                    duration_ms=int(duration) if duration is not None else None,
                    error_message=message,
                    stack_trace=stack,
                    external_test_id=test.get("uuid"),
                ))
        tests.extend(_walk_mochawesome_suites(result.get("suites") or [], root_path))

    passed = int(stats.get("passes", sum(t.status == TestStatus.PASSED for t in tests)))
    failed = int(stats.get("failures", sum(t.status == TestStatus.FAILED for t in tests)))
    skipped = int(stats.get("pending", stats.get("skipped", sum(t.status == TestStatus.SKIPPED for t in tests))))
    total = int(stats.get("tests", len(tests)))
    unknown = max(0, total - passed - failed - skipped)
    started_at = _parse_datetime(stats.get("start"))
    identity_parts = (
        filename,
        str(stats.get("start", "")),
        str(stats.get("end", "")),
        str(stats.get("duration", "")),
        str(payload.get("meta", {}).get("mochawesome", {}).get("version", "")),
    )
    execution_id = _stable_id(*identity_parts)
    return ReportEnvelope(
        project=payload.get("project") or "cypress-project",
        framework=payload.get("framework") or "cypress",
        execution_id=execution_id,
        source_type=SourceType.MANUAL_UPLOAD,
        generated_at=_parse_datetime(stats.get("end")) or datetime.now(timezone.utc),
        started_at=started_at,
        duration_ms=int(stats["duration"]) if stats.get("duration") is not None else None,
        original_filename=filename,
        summary=ExecutionSummary(
            total=total, passed=passed, failed=failed, skipped=skipped, unknown=unknown
        ),
        tests=tests,
        metadata={"source_format": "mochawesome", "raw_stats": stats},
    )


def normalize_junit_xml(raw: bytes, filename: str) -> ReportEnvelope:
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid XML: {exc}") from exc

    suites = [root] if root.tag == "testsuite" else list(root.findall(".//testsuite"))
    tests: list[TestResult] = []
    total = failures = skipped = duration_ms = 0
    for suite in suites:
        suite_name = suite.attrib.get("name", "unnamed-suite")
        for case in suite.findall("testcase"):
            total += 1
            seconds = float(case.attrib.get("time", 0) or 0)
            case_duration_ms = round(seconds * 1000)
            duration_ms += case_duration_ms
            failure, error, skip = case.find("failure"), case.find("error"), case.find("skipped")
            status, message, stack = TestStatus.PASSED, None, None
            if failure is not None or error is not None:
                node = failure if failure is not None else error
                status = TestStatus.FAILED
                failures += 1
                message = node.attrib.get("message") or (node.text or "").strip() or None
                stack = (node.text or "").strip() or None
            elif skip is not None:
                status = TestStatus.SKIPPED
                skipped += 1
            tests.append(TestResult(
                name=case.attrib.get("name", "unnamed-test"),
                suite=case.attrib.get("classname") or suite_name,
                status=status,
                duration_ms=case_duration_ms,
                error_message=message,
                stack_trace=stack,
            ))

    return ReportEnvelope(
        project="unassigned",
        framework="junit",
        execution_id=_stable_id(filename, str(total), str(failures), str(skipped), str(duration_ms)),
        source_type=SourceType.MANUAL_UPLOAD,
        original_filename=filename,
        duration_ms=duration_ms,
        summary=ExecutionSummary(
            total=total, passed=total - failures - skipped, failed=failures, skipped=skipped
        ),
        tests=tests,
        metadata={"source_format": "junit_xml"},
    )
