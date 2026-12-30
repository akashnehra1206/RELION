"""Deterministic grouping of recurring test failures across executions."""
from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from typing import Any

from relion_api.contracts.report import TestResult, TestStatus
from relion_api.services.failure_classifier import classify_failure


def normalize_failure_signature(message: str | None, stack_trace: str | None) -> str:
    """Remove volatile values while retaining the diagnostic wording."""
    text = (message or "").strip() or (stack_trace or "").strip()
    text = text.lower()
    text = re.sub(r"0x[0-9a-f]+", "<address>", text)
    text = re.sub(r"\b[0-9a-f]{8}-[0-9a-f-]{27,}\b", "<uuid>", text)
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}(?:t[0-9:.z+-]+)?\b", "<datetime>", text)
    text = re.sub(r"\b\d+\b", "<n>", text)
    text = re.sub(r"\s+", " ", text)
    return text[:1200]


def cluster_failures(executions: list[Any], *, limit: int = 50) -> dict[str, Any]:
    """Cluster persisted failed test rows by category and normalized evidence."""
    groups: dict[str, dict[str, Any]] = {}
    for execution in executions:
        for test in execution.tests:
            if test.status != TestStatus.FAILED.value:
                continue
            classification = classify_failure(
                TestResult(
                    name=test.name,
                    status=TestStatus.FAILED,
                    error_message=test.error_message,
                    stack_trace=test.stack_trace,
                )
            )
            category = classification.primary_category if classification else "unknown"
            signature = normalize_failure_signature(test.error_message, test.stack_trace)
            if not signature:
                signature = f"test:{test.name.lower()}"
            digest = hashlib.sha256(f"{category}|{signature}".encode("utf-8")).hexdigest()[:16]
            cluster = groups.setdefault(
                digest,
                {
                    "cluster_id": digest,
                    "category": category,
                    "signature": signature,
                    "occurrences": 0,
                    "execution_ids": set(),
                    "tests": set(),
                    "frameworks": Counter(),
                    "projects": set(),
                    "sample_message": test.error_message or test.stack_trace or "",
                    "sample_test": test.name,
                    "latest_execution_at": execution.created_at.isoformat(),
                },
            )
            cluster["occurrences"] += 1
            cluster["execution_ids"].add(execution.id)
            cluster["tests"].add(test.name)
            cluster["frameworks"][execution.framework] += 1
            cluster["projects"].add(execution.project.slug)
            if execution.created_at.isoformat() > cluster["latest_execution_at"]:
                cluster["latest_execution_at"] = execution.created_at.isoformat()

    items = []
    for cluster in groups.values():
        items.append({
            **{key: value for key, value in cluster.items()
               if key not in {"execution_ids", "tests", "frameworks", "projects"}},
            "affected_executions": len(cluster["execution_ids"]),
            "affected_tests": sorted(cluster["tests"]),
            "frameworks": dict(cluster["frameworks"]),
            "projects": sorted(cluster["projects"]),
        })
    items.sort(key=lambda item: (-item["affected_executions"], -item["occurrences"], item["cluster_id"]))
    return {"total_clusters": len(items), "total_failures": sum(item["occurrences"] for item in items),
            "items": items[:limit], "limit": limit}
