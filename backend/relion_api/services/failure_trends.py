"""Deterministic execution trends and flaky-test candidate analysis."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from typing import Any

FLAKINESS_POLICY = {
    "version": "1.0.0",
    "minimum_observations": 5,
    "minimum_passed": 2,
    "minimum_failed": 2,
    "minimum_transitions": 2,
    "failure_rate_min": 0.20,
    "failure_rate_max": 0.80,
    "observation_unit": "one test identity per distinct execution",
}


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _normalise(value: str | None) -> str:
    return re.sub(r"\s+", " ", (value or "").strip()).casefold()


def _test_identity(test: Any) -> str:
    external_id = _normalise(getattr(test, "external_test_id", None))
    if external_id:
        return f"external:{external_id}"
    suite = _normalise(getattr(test, "suite", None))
    name = _normalise(getattr(test, "name", None))
    if suite:
        return f"suite:{suite}::test:{name}"
    return f"test:{name}"


def _execution_project(execution: Any) -> str:
    project = getattr(execution, "project", None)
    return getattr(project, "slug", "") or ""


def build_failure_trends(executions: list[Any], *, limit: int = 50) -> dict[str, Any]:
    """Build daily outcome trends and evidence-backed flaky-test candidates."""
    daily: dict[str, dict[str, Any]] = {}
    totals = {
        "executions": 0, "tests": 0, "passed": 0, "failed": 0,
        "skipped": 0, "unknown": 0,
    }
    observations: dict[tuple[str, str], dict[int, dict[str, Any]]] = defaultdict(dict)

    ordered_executions = sorted(
        executions,
        key=lambda item: (_utc(item.created_at), item.id),
    )
    for execution in ordered_executions:
        created_at = _utc(execution.created_at)
        day = created_at.date().isoformat()
        bucket = daily.setdefault(day, {
            "date": day, "executions": 0, "tests": 0, "passed": 0,
            "failed": 0, "skipped": 0, "unknown": 0,
        })
        bucket["executions"] += 1
        totals["executions"] += 1
        for field in ("total", "passed", "failed", "skipped", "unknown"):
            value = int(getattr(execution, field, 0) or 0)
            bucket["tests" if field == "total" else field] += value
            totals["tests" if field == "total" else field] += value

        project = _execution_project(execution)
        # A test can contribute at most one observation per execution.
        per_execution: dict[str, Any] = {}
        for test in getattr(execution, "tests", []) or []:
            identity = _test_identity(test)
            if not identity or identity == "test:":
                continue
            existing = per_execution.get(identity)
            if existing is None or getattr(test, "id", 0) > getattr(existing, "id", 0):
                per_execution[identity] = test
        for identity, test in per_execution.items():
            status = str(getattr(test, "status", "")).lower()
            if status not in {"passed", "failed"}:
                continue
            key = (project, identity)
            observations[key][execution.id] = {
                "execution_id": execution.id,
                "created_at": created_at,
                "status": status,
                "framework": execution.framework,
                "branch": getattr(execution, "branch", None),
                "commit_sha": getattr(execution, "commit_sha", None),
                "run_url": getattr(execution, "run_url", None),
                "test_name": getattr(test, "name", ""),
                "suite": getattr(test, "suite", None),
            }

    trend_items = []
    for bucket in daily.values():
        denominator = bucket["passed"] + bucket["failed"]
        trend_items.append({
            **bucket,
            "pass_rate": round(bucket["passed"] / denominator * 100, 2) if denominator else None,
            "failure_rate": round(bucket["failed"] / denominator * 100, 2) if denominator else None,
        })

    overall_denominator = totals["passed"] + totals["failed"]
    overall = {
        **totals,
        "pass_rate": round(totals["passed"] / overall_denominator * 100, 2)
        if overall_denominator else None,
        "failure_rate": round(totals["failed"] / overall_denominator * 100, 2)
        if overall_denominator else None,
    }

    candidates = []
    for (project, identity), by_execution in observations.items():
        history = sorted(
            by_execution.values(),
            key=lambda item: (item["created_at"], item["execution_id"]),
        )
        passed = sum(item["status"] == "passed" for item in history)
        failed = sum(item["status"] == "failed" for item in history)
        count = passed + failed
        transitions = sum(
            history[index]["status"] != history[index - 1]["status"]
            for index in range(1, len(history))
        )
        failure_rate = failed / count if count else 0.0
        policy = FLAKINESS_POLICY
        if (
            count < policy["minimum_observations"]
            or passed < policy["minimum_passed"]
            or failed < policy["minimum_failed"]
            or transitions < policy["minimum_transitions"]
            or not policy["failure_rate_min"] <= failure_rate <= policy["failure_rate_max"]
        ):
            continue
        frameworks = Counter(item["framework"] for item in history)
        latest = history[-1]
        candidates.append({
            "project": project,
            "test_identity": identity,
            "test_name": latest["test_name"],
            "suite": latest["suite"],
            "observations": count,
            "passed": passed,
            "failed": failed,
            "failure_rate": round(failure_rate * 100, 2),
            "transitions": transitions,
            "frameworks": dict(sorted(frameworks.items())),
            "first_seen": history[0]["created_at"].isoformat(),
            "last_seen": latest["created_at"].isoformat(),
            "history": [{
                "execution_id": item["execution_id"],
                "created_at": item["created_at"].isoformat(),
                "status": item["status"],
                "framework": item["framework"],
                "branch": item["branch"],
                "commit_sha": item["commit_sha"],
                "run_url": item["run_url"],
            } for item in history],
        })

    candidates.sort(key=lambda item: (
        -item["observations"],
        -item["transitions"],
        abs(item["failure_rate"] - 50.0),
        item["project"],
        item["test_identity"],
    ))
    return {
        "trend": {"overall": overall, "daily": trend_items},
        "flakiness_policy": dict(FLAKINESS_POLICY),
        "flaky_candidates": {
            "count": len(candidates),
            "items": candidates[:limit],
            "limit": limit,
        },
    }
