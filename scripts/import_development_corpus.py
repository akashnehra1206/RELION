"""Import the reviewed benchmark and synthetic fixture corpora into a development database.

This is opt-in, idempotent and refuses to run when RELION_ENV is production.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from relion_api.contracts.report import ExecutionSummary, ReportEnvelope, SourceType, TestResult, TestStatus
from relion_api.services.normalizer import normalize_junit_xml, normalize_json_report
from relion_api.services.persistence import persist_report

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = ROOT / "tests" / "fixtures" / "failure_intelligence"
BENCHMARK_ROOT = FIXTURE_ROOT / "benchmark"


def import_benchmark_records(db) -> tuple[int, int]:
    manifest = json.loads((BENCHMARK_ROOT / "manifest.json").read_text(encoding="utf-8"))
    imported = duplicates = 0
    for record in manifest.get("records", []):
        if record.get("licence_review_status") != "approved" or record.get("sensitive_data_review_status") != "approved":
            raise ValueError(f"Refusing unreviewed benchmark record: {record.get('path')}")
        path = BENCHMARK_ROOT / record["local_path"]
        raw = path.read_bytes()
        if record["format"] == "xml":
            report = normalize_junit_xml(raw, filename=path.name)
        elif record["format"] == "json":
            report = normalize_json_report(json.loads(raw), filename=path.name)
        else:
            raise ValueError(f"Unsupported benchmark format: {record['format']}")
        report = report.model_copy(update={
            "project": "relion-benchmark-corpus",
            "source_reference": f"{record['repository_url']}/blob/{record['commit_sha']}/{record['path']}",
            "metadata": {
                **report.metadata,
                "data_class": "benchmark",
                "environment": os.getenv("RELION_ENV", "development"),
                "data_origin": "external_benchmark",
                "source_type": report.source_type.value,
                "benchmark_source_id": record["source_id"],
                "benchmark_commit": record["commit_sha"],
                "benchmark_path": record["path"],
                "benchmark_sha256": record["content_sha256"],
                "licence_review_status": record["licence_review_status"],
                "sensitive_data_review_status": record["sensitive_data_review_status"],
            },
        })
        _, created = persist_report(db, report, raw)
        imported += int(created)
        duplicates += int(not created)
    return imported, duplicates


def import_synthetic_records(db) -> tuple[int, int]:
    corpus = json.loads((FIXTURE_ROOT / "failure_corpus.json").read_text(encoding="utf-8"))
    imported = duplicates = 0
    for case in corpus.get("reports", []):
        tests = [
            TestResult(
                name=item.get("name") or "unnamed test",
                status=TestStatus(item.get("status", "unknown")),
                error_message=item.get("error_message"),
                stack_trace=item.get("stack_trace"),
            )
            for item in case.get("tests", [])
        ]
        passed = sum(test.status == TestStatus.PASSED for test in tests)
        failed = sum(test.status == TestStatus.FAILED for test in tests)
        skipped = sum(test.status == TestStatus.SKIPPED for test in tests)
        unknown = len(tests) - passed - failed - skipped
        raw = json.dumps(case, sort_keys=True).encode("utf-8")
        report = ReportEnvelope(
            project="relion-synthetic-corpus",
            framework=case.get("framework", "unknown"),
            execution_id=case["case_id"],
            source_type=SourceType.LOCAL_AGENT,
            source_reference=f"synthetic://failure-corpus/{case['case_id']}",
            original_filename=f"{case['case_id']}.json",
            summary=ExecutionSummary(
                total=len(tests), passed=passed, failed=failed, skipped=skipped, unknown=unknown
            ),
            tests=tests,
            metadata={
                "data_class": "synthetic",
                "environment": os.getenv("RELION_ENV", "development"),
                "data_origin": "synthetic_fixture",
                "source_type": SourceType.LOCAL_AGENT.value,
                "synthetic_case_id": case["case_id"],
                "expected_category": case.get("expected_category"),
                "corpus_version": corpus.get("corpus_version"),
            },
        )
        _, created = persist_report(db, report, raw)
        imported += int(created)
        duplicates += int(not created)
    return imported, duplicates


def main() -> int:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    from relion_api.db.session import SessionLocal

    if os.getenv("RELION_ALLOW_NON_REAL_INGESTION", "false").lower() != "true":
        raise SystemExit("Set RELION_ALLOW_NON_REAL_INGESTION=true to opt in to development corpus import.")
    if os.getenv("RELION_ENV", "development").lower() == "production":
        raise SystemExit("Refusing to import development data when RELION_ENV=production.")
    with SessionLocal() as db:
        benchmark = import_benchmark_records(db)
        synthetic = import_synthetic_records(db)
    print(f"Benchmark records: {benchmark[0]} imported, {benchmark[1]} already present.")
    print(f"Synthetic scenarios: {synthetic[0]} imported, {synthetic[1]} already present.")
    print("Refresh Quality Lab to see the data-class inventory and execution details.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
