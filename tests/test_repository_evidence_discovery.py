import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from relion_api.db.base import Base
from relion_api.services import discovery


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_register_repository_persists_evidence_patterns(monkeypatch):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "token")
    monkeypatch.setenv("RELION_GITHUB_ALLOWED_REPOSITORIES", "akashnehra1206/Cypress-Automation")
    with _db() as db:
        item = discovery.register_repository(
            db,
            repository="akashnehra1206/Cypress-Automation",
            project="cypress",
            framework="cypress",
            source_type="repository",
            report_path="mochawesome-report/mochawesome.json",
            evidence_patterns=["cypress/screenshots/**/*.png", "cypress/videos/**/*.mp4"],
        )
        assert item.evidence_patterns == [
            "cypress/screenshots/**/*.png",
            "cypress/videos/**/*.mp4",
        ]


@pytest.mark.parametrize(
    "pattern",
    ["../**/*.png", "/tmp/*.png", r"cypress\\screenshots\\*.png", "*.exe"],
)
def test_register_repository_rejects_unsafe_or_unsupported_evidence_patterns(monkeypatch, pattern):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "token")
    monkeypatch.setenv("RELION_GITHUB_ALLOWED_REPOSITORIES", "akashnehra1206/Cypress-Automation")
    with _db() as db:
        with pytest.raises(HTTPException) as exc_info:
            discovery.register_repository(
                db,
                repository="akashnehra1206/Cypress-Automation",
                project="cypress",
                framework="cypress",
                source_type="repository",
                report_path="mochawesome-report/mochawesome.json",
                evidence_patterns=[pattern],
            )
        assert exc_info.value.status_code == 422


def test_repository_scan_resolves_patterns_at_report_commit(monkeypatch):
    monkeypatch.setenv("RELION_GITHUB_TOKEN", "token")
    monkeypatch.setenv("RELION_GITHUB_ALLOWED_REPOSITORIES", "akashnehra1206/Cypress-Automation")
    with _db() as db:
        item = discovery.register_repository(
            db,
            repository="akashnehra1206/Cypress-Automation",
            project="cypress",
            framework="cypress",
            source_type="repository",
            report_path="mochawesome-report/mochawesome.json",
            evidence_patterns=["cypress/screenshots/**/*.png", "cypress/videos/**/*.mp4"],
        )
        calls = []

        def request(url):
            calls.append(url)
            if url.endswith("/commits/main"):
                return {"sha": "a" * 40}
            if "/git/trees/" in url:
                return {
                    "truncated": False,
                    "tree": [
                        {"path": "cypress/screenshots/login/failure.png", "type": "blob"},
                        {"path": "cypress/videos/login.mp4", "type": "blob"},
                        {"path": "cypress/fixtures/input.json", "type": "blob"},
                    ],
                }
            raise AssertionError(url)

        monkeypatch.setattr(discovery, "_request", request)
        ingested = []

        def ingest(db, **kwargs):
            ingested.append(kwargs)
            return {"status": "ingested", "execution_id": 1}

        monkeypatch.setattr(discovery, "ingest_repository_report", ingest)
        result = discovery.scan_repositories(db)

        assert result["registered"] == 1
        assert ingested[0]["commit_sha"] == "a" * 40
        assert ingested[0]["evidence_paths"] == [
            "cypress/screenshots/login/failure.png",
            "cypress/videos/login.mp4",
        ]
        assert item.last_commit_sha == "a" * 40
        assert any("/git/trees/" in url for url in calls)


def test_repository_evidence_discovery_rejects_truncated_tree(monkeypatch):
    monkeypatch.setattr(
        discovery,
        "_request",
        lambda url: {"truncated": True, "tree": []},
    )
    with pytest.raises(HTTPException) as exc_info:
        discovery._repository_evidence_paths("owner", "repo", "a" * 40, ["**/*.png"])
    assert exc_info.value.status_code == 413
