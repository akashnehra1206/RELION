from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from relion_api.db.base import Base
from relion_api.db.models import RepositoryIntegration
from relion_api.services import discovery


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_register_actions_repository_and_reject_duplicate(monkeypatch):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "token")
    monkeypatch.setenv("RELION_GITHUB_ALLOWED_REPOSITORIES", "akashnehra1206/playwright-typescript-automation-framework")
    with _db() as db:
        item = discovery.register_repository(
            db, repository="akashnehra1206/playwright-typescript-automation-framework",
            project="playwright", framework="playwright", source_type="actions",
            artifact_name="playwright-relion-report",
        )
        assert item.enabled is True
        assert item.last_run_id is None
        try:
            discovery.register_repository(
                db, repository=item.repository, project="playwright",
                framework="playwright", source_type="actions",
                artifact_name="playwright-relion-report",
            )
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 409
        else:
            raise AssertionError("Duplicate repository source must be rejected.")


def test_actions_scan_ingests_only_runs_newer_than_cursor(monkeypatch):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "token")
    monkeypatch.setenv("RELION_GITHUB_ALLOWED_REPOSITORIES", "akashnehra1206/playwright-typescript-automation-framework")
    with _db() as db:
        item = RepositoryIntegration(
            repository="akashnehra1206/playwright-typescript-automation-framework",
            project_slug="playwright", framework="playwright", source_type="actions",
            artifact_name="playwright-relion-report", branch="main", last_run_id=10,
        )
        db.add(item)
        db.commit()

        monkeypatch.setattr(discovery, "_request", lambda url: {
            "workflow_runs": [{"id": 10}, {"id": 11}, {"id": 12}]
        })
        calls = []
        def ingest(db, **kwargs):
            calls.append(kwargs["run_id"])
            return {"status": "ingested", "execution_id": kwargs["run_id"]}
        monkeypatch.setattr(discovery, "ingest_actions_artifact", ingest)

        result = discovery.scan_repositories(db)
        assert calls == [11, 12]
        assert item.last_run_id == 12
        assert [row["run_id"] for row in result["results"]] == [11, 12]


def test_repository_scan_only_ingests_changed_commit(monkeypatch):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "token")
    monkeypatch.setenv("RELION_GITHUB_ALLOWED_REPOSITORIES", "akashnehra1206/Cypress-Automation")
    with _db() as db:
        item = RepositoryIntegration(
            repository="akashnehra1206/Cypress-Automation", project_slug="cypress",
            framework="cypress", source_type="repository",
            report_path="mochawesome-report/mochawesome.json", branch="main",
            last_commit_sha="a" * 40,
        )
        db.add(item)
        db.commit()
        monkeypatch.setattr(discovery, "_request", lambda url: {"sha": "a" * 40})
        monkeypatch.setattr(discovery, "ingest_repository_report",
                            lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("unchanged commit")))
        result = discovery.scan_repositories(db)
        assert result["results"][0]["status"] == "no_report_change"
        assert db.scalar(select(RepositoryIntegration)).last_commit_sha == "a" * 40



def test_actions_scan_paginates_until_saved_cursor(monkeypatch):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "token")
    monkeypatch.setenv(
        "RELION_GITHUB_ALLOWED_REPOSITORIES",
        "akashnehra1206/playwright-typescript-automation-framework",
    )
    with _db() as db:
        item = RepositoryIntegration(
            repository="akashnehra1206/playwright-typescript-automation-framework",
            project_slug="playwright",
            framework="playwright",
            source_type="actions",
            artifact_name="playwright-relion-report",
            branch="main",
            last_run_id=5,
        )
        db.add(item)
        db.commit()

        requested_urls = []

        def request(url):
            requested_urls.append(url)
            if "page=1" in url:
                return {"workflow_runs": [{"id": run_id} for run_id in range(300, 200, -1)]}
            return {"workflow_runs": [{"id": 5}, {"id": 4}]}

        monkeypatch.setattr(discovery, "_request", request)
        ingested = []
        monkeypatch.setattr(
            discovery,
            "ingest_actions_artifact",
            lambda db, **kwargs: (
                ingested.append(kwargs["run_id"])
                or {"status": "ingested", "execution_id": kwargs["run_id"]}
            ),
        )

        discovery.scan_repositories(db)

        assert len(requested_urls) == 2
        assert ingested == list(range(201, 301))
        assert item.last_run_id == 300


def test_actions_scan_does_not_advance_cursor_past_failed_run(monkeypatch):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "token")
    monkeypatch.setenv(
        "RELION_GITHUB_ALLOWED_REPOSITORIES",
        "akashnehra1206/playwright-typescript-automation-framework",
    )
    with _db() as db:
        item = RepositoryIntegration(
            repository="akashnehra1206/playwright-typescript-automation-framework",
            project_slug="playwright",
            framework="playwright",
            source_type="actions",
            artifact_name="playwright-relion-report",
            branch="main",
            last_run_id=10,
        )
        db.add(item)
        db.commit()
        monkeypatch.setattr(
            discovery,
            "_request",
            lambda url: {"workflow_runs": [{"id": 12}, {"id": 11}]},
        )
        calls = []

        def ingest(db, **kwargs):
            calls.append(kwargs["run_id"])
            if kwargs["run_id"] == 12:
                raise RuntimeError("artifact temporarily unavailable")
            return {"status": "ingested", "execution_id": kwargs["run_id"]}

        monkeypatch.setattr(discovery, "ingest_actions_artifact", ingest)

        result = discovery.scan_repositories(db)

        assert calls == [11, 12]
        assert item.last_run_id == 11
        assert result["results"][-1]["status"] == "error"
        assert result["results"][-1]["run_id"] == 12
