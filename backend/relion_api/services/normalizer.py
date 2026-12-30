import hashlib
from datetime import datetime, timezone
from defusedxml import ElementTree as ET
from relion_api.contracts.report import ExecutionSummary, ReportEnvelope, SourceType, TestResult, TestStatus

def _stable_id(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:24]

def normalize_json_report(payload: dict, filename: str) -> ReportEnvelope:
    if "summary" in payload and "tests" in payload and "execution_id" in payload:
        data = dict(payload)
        data.setdefault("source_type", SourceType.MANUAL_UPLOAD)
        data.setdefault("original_filename", filename)
        return ReportEnvelope.model_validate(data)
    stats = payload.get("stats", {}) or {}
    results = []
    for suite in payload.get("results", []) or []:
        for test in suite.get("tests", []) or []:
            for attempt in test.get("attempts", []) or []:
                state = str(attempt.get("state", "unknown")).lower()
                status = {"passed": TestStatus.PASSED, "failed": TestStatus.FAILED, "pending": TestStatus.SKIPPED, "skipped": TestStatus.SKIPPED}.get(state, TestStatus.UNKNOWN)
                err = attempt.get("error") or {}
                results.append(TestResult(name=test.get("title") or "Unnamed test", suite=" / ".join(suite.get("suites", []) or []), status=status, duration_ms=attempt.get("duration"), error_message=err.get("message") if isinstance(err, dict) else str(err or "") or None, stack_trace=err.get("stack") if isinstance(err, dict) else None))
    passed = int(stats.get("passes", sum(t.status == TestStatus.PASSED for t in results)))
    failed = int(stats.get("failures", sum(t.status == TestStatus.FAILED for t in results)))
    skipped = int(stats.get("pending", sum(t.status == TestStatus.SKIPPED for t in results)))
    total = int(stats.get("tests", len(results)))
    execution_id = _stable_id(filename, str(stats.get("start", "")), str(stats.get("duration", "")))
    started = stats.get("start")
    try:
        started_at = datetime.fromisoformat(started.replace("Z", "+00:00")) if started else None
    except (ValueError, AttributeError):
        started_at = None
    return ReportEnvelope(project=payload.get("project") or "cypress-project", framework="cypress", execution_id=execution_id, source_type=SourceType.MANUAL_UPLOAD, generated_at=datetime.now(timezone.utc), started_at=started_at, duration_ms=int(stats["duration"]) if stats.get("duration") is not None else None, original_filename=filename, summary=ExecutionSummary(total=total, passed=passed, failed=failed, skipped=skipped), tests=results, metadata={"source_format": "mochawesome", "raw_stats": stats})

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
            duration_ms += int(seconds * 1000)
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
            tests.append(TestResult(name=case.attrib.get("name", "unnamed-test"), suite=suite_name, status=status, duration_ms=int(seconds * 1000), error_message=message, stack_trace=stack))
    return ReportEnvelope(project="unassigned", framework="junit", execution_id=_stable_id(filename, str(total), str(failures), str(duration_ms)), source_type=SourceType.MANUAL_UPLOAD, original_filename=filename, duration_ms=duration_ms, summary=ExecutionSummary(total=total, passed=total-failures-skipped, failed=failures, skipped=skipped), tests=tests, metadata={"source_format": "junit_xml"})
