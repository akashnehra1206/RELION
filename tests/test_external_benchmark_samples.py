from pathlib import Path

from relion_api.contracts.report import TestStatus
from relion_api.services.normalizer import normalize_junit_xml


BENCHMARK_ROOT = (
    Path(__file__).parent
    / "fixtures"
    / "failure_intelligence"
    / "benchmark"
    / "samples"
)


def test_acquired_external_junit_samples_normalize_individually():
    cases = [
        ("forge/soapui-junit.xml", 9, 1, 0),
        ("qa-ai-analysis-lab/current.xml", 5, 2, 0),
        ("qa-ai-analysis-lab/run-01.xml", 5, 1, 0),
        ("qa-ai-analysis-lab/run-02.xml", 5, 1, 0),
    ]

    for relative_path, expected_total, expected_failed, expected_skipped in cases:
        path = BENCHMARK_ROOT / relative_path
        report = normalize_junit_xml(path.read_bytes(), path.name)

        assert report.summary.total == expected_total, relative_path
        assert report.summary.failed == expected_failed, relative_path
        assert report.summary.skipped == expected_skipped, relative_path
        assert len(report.tests) == expected_total, relative_path
        assert sum(test.status == TestStatus.PASSED for test in report.tests) == (
            expected_total - expected_failed - expected_skipped
        ), relative_path
