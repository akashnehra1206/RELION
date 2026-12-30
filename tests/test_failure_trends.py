from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from relion_api.services.failure_trends import build_failure_trends


def _execution(day, execution_id, status_rows, *, project="web", framework="playwright"):
    passed = sum(status == "passed" for status, _, _ in status_rows)
    failed = sum(status == "failed" for status, _, _ in status_rows)
    skipped = sum(status == "skipped" for status, _, _ in status_rows)
    unknown = sum(status == "unknown" for status, _, _ in status_rows)
    tests = [
        SimpleNamespace(
            id=index,
            name=name,
            suite=suite,
            external_test_id=None,
            status=status,
        )
        for index, (status, name, suite) in enumerate(status_rows, start=1)
    ]
    return SimpleNamespace(
        id=execution_id,
        project=SimpleNamespace(slug=project),
        framework=framework,
        branch="main",
        commit_sha=f"commit-{execution_id}",
        run_url=None,
        created_at=datetime(2026, 12, day, tzinfo=UTC),
        total=len(status_rows),
        passed=passed,
        failed=failed,
        skipped=skipped,
        unknown=unknown,
        tests=tests,
    )


def test_daily_trends_and_rates_reconcile_with_execution_totals():
    executions = [
        _execution(29, 1, [
            ("passed", "checkout", "orders"),
            ("failed", "payment", "orders"),
            ("skipped", "refund", "orders"),
        ]),
        _execution(29, 2, [
            ("passed", "login", "auth"),
            ("unknown", "profile", "account"),
        ]),
        _execution(30, 3, [
            ("failed", "search", "catalog"),
        ]),
    ]

    result = build_failure_trends(executions)

    assert result["trend"]["overall"] == {
        "executions": 3,
        "tests": 6,
        "passed": 2,
        "failed": 2,
        "skipped": 1,
        "unknown": 1,
        "pass_rate": 50.0,
        "failure_rate": 50.0,
    }
    assert result["trend"]["daily"] == [
        {
            "date": "2026-12-29",
            "executions": 2,
            "tests": 5,
            "passed": 2,
            "failed": 1,
            "skipped": 1,
            "unknown": 1,
            "pass_rate": 66.67,
            "failure_rate": 33.33,
        },
        {
            "date": "2026-12-30",
            "executions": 1,
            "tests": 1,
            "passed": 0,
            "failed": 1,
            "skipped": 0,
            "unknown": 0,
            "pass_rate": 0.0,
            "failure_rate": 100.0,
        },
    ]


def test_flaky_candidate_requires_minimum_observations_and_transitions():
    outcomes = ["passed", "failed", "passed", "failed", "passed"]
    executions = [
        _execution(day, index, [(status, "checkout", "orders")])
        for index, (day, status) in enumerate(zip([1, 2, 3, 4, 5], outcomes), start=1)
    ]

    result = build_failure_trends(executions)

    assert result["flaky_candidates"]["count"] == 1
    candidate = result["flaky_candidates"]["items"][0]
    assert candidate["test_identity"] == "suite:orders::test:checkout"
    assert candidate["observations"] == 5
    assert candidate["passed"] == 3
    assert candidate["failed"] == 2
    assert candidate["failure_rate"] == 40.0
    assert candidate["transitions"] == 4
    assert len(candidate["history"]) == 5


def test_five_observations_without_two_transitions_are_not_flaky():
    executions = [
        _execution(day, index, [(status, "checkout", "orders")])
        for index, (day, status) in enumerate(
            zip([1, 2, 3, 4, 5], ["passed", "passed", "passed", "failed", "failed"]),
            start=1,
        )
    ]

    result = build_failure_trends(executions)

    assert result["flaky_candidates"]["count"] == 0


def test_test_identity_is_scoped_to_project():
    executions = [
        _execution(day, index, [(status, "checkout", "orders")], project=project)
        for index, (day, status, project) in enumerate(
            [
                (1, "passed", "web"),
                (2, "failed", "web"),
                (3, "passed", "api"),
                (4, "failed", "api"),
                (5, "passed", "web"),
                (6, "failed", "web"),
                (7, "passed", "api"),
                (8, "failed", "api"),
                (9, "passed", "web"),
                (10, "failed", "api"),
            ],
            start=1,
        )
    ]

    result = build_failure_trends(executions)

    assert result["flaky_candidates"]["count"] == 2
    assert {item["project"] for item in result["flaky_candidates"]["items"]} == {"web", "api"}


def test_duplicate_test_rows_in_one_execution_count_once():
    first = _execution(1, 1, [
        ("passed", "checkout", "orders"),
        ("failed", "checkout", "orders"),
    ])
    remaining = [
        _execution(day, index, [(status, "checkout", "orders")])
        for index, (day, status) in enumerate(
            zip([2, 3, 4, 5], ["passed", "failed", "passed", "failed"]),
            start=2,
        )
    ]

    result = build_failure_trends([first, *remaining])

    assert result["flaky_candidates"]["count"] == 1
    assert result["flaky_candidates"]["items"][0]["observations"] == 5


def test_empty_dataset_has_stable_empty_response():
    result = build_failure_trends([])

    assert result["trend"]["overall"]["executions"] == 0
    assert result["trend"]["overall"]["pass_rate"] is None
    assert result["trend"]["daily"] == []
    assert result["flaky_candidates"] == {"count": 0, "items": [], "limit": 50}


def test_skipped_and_unknown_only_day_has_null_rates():
    result = build_failure_trends([
        _execution(30, 1, [
            ("skipped", "ignored", "suite"),
            ("unknown", "unclassified", "suite"),
        ])
    ])

    day = result["trend"]["daily"][0]
    assert day["skipped"] == 1
    assert day["unknown"] == 1
    assert day["pass_rate"] is None
    assert day["failure_rate"] is None
