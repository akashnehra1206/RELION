from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from relion_api.db.base import Base
from relion_api.db.session import get_db
from relion_api.routes.test_data_factory import router


def _client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    app = FastAPI()
    app.include_router(router, prefix="/api/v1")

    def override_get_db():
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine


def _payload(**overrides):
    payload = {
        "project_slug": "checkout",
        "name": "Synthetic checkout users",
        "framework": "playwright_typescript",
        "fields": [
            {"name": "email", "type": "email", "max_length": 40},
            {"name": "age", "type": "integer", "minimum": 18, "maximum": 65},
            {"name": "country", "type": "enum", "options": ["IN", "GB"]},
        ],
        "target_record_count": 12,
        "seed": 42,
    }
    payload.update(overrides)
    return payload


def test_dataset_api_create_list_get_and_duplicate_conflict():
    client, engine = _client()
    try:
        created = client.post("/api/v1/test-data/datasets", json=_payload())
        assert created.status_code == 201
        result = created.json()
        assert result["project_slug"] == "checkout"
        assert result["status"] == "draft"
        assert result["record_count"] == 0
        assert result["metadata"]["data_class"] == "synthetic"
        assert result["metadata"]["data_origin"] == "relion_test_data_factory"

        duplicate = client.post("/api/v1/test-data/datasets", json=_payload())
        assert duplicate.status_code == 409

        listed = client.get("/api/v1/test-data/datasets", params={"project_slug": "checkout"})
        assert listed.status_code == 200
        assert len(listed.json()) == 1

        detail = client.get(f"/api/v1/test-data/datasets/{result['id']}")
        assert detail.status_code == 200
        assert detail.json()["name"] == "Synthetic checkout users"

        missing = client.get("/api/v1/test-data/datasets/999")
        assert missing.status_code == 404
    finally:
        client.close()
        engine.dispose()


def test_generate_persists_records_and_marks_synthetic_provenance():
    client, engine = _client()
    try:
        created = client.post("/api/v1/test-data/datasets", json=_payload())
        dataset_id = created.json()["id"]

        generated = client.post(f"/api/v1/test-data/datasets/{dataset_id}/generate")
        assert generated.status_code == 200
        result = generated.json()
        assert result["status"] == "ready"
        assert result["record_count"] == 12
        assert result["seed"] == 42
        assert result["metadata"]["data_class"] == "synthetic"
        assert result["metadata"]["generator_version"] == "1.0.0"

        records = client.get(f"/api/v1/test-data/datasets/{dataset_id}/records")
        assert records.status_code == 200
        assert len(records.json()) == 12
        assert [row["record_index"] for row in records.json()] == list(range(12))
        assert all(row["data"]["email"].endswith("@example.test") for row in records.json())
        assert all(18 <= row["data"]["age"] <= 65 for row in records.json())

        first_records = [row["data"] for row in records.json()]
        client.post(f"/api/v1/test-data/datasets/{dataset_id}/generate")
        replayed = client.get(f"/api/v1/test-data/datasets/{dataset_id}/records").json()
        assert [row["data"] for row in replayed] == first_records
    finally:
        client.close()
        engine.dispose()


def test_dataset_records_are_paginated_and_archived_dataset_cannot_generate():
    client, engine = _client()
    try:
        created = client.post(
            "/api/v1/test-data/datasets",
            json=_payload(target_record_count=5),
        )
        dataset_id = created.json()["id"]
        client.post(f"/api/v1/test-data/datasets/{dataset_id}/generate")

        page = client.get(
            f"/api/v1/test-data/datasets/{dataset_id}/records",
            params={"limit": 2, "offset": 2},
        )
        assert page.status_code == 200
        assert [item["record_index"] for item in page.json()] == [2, 3]

        with engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE test_data_sets SET status = 'archived' WHERE id = ?",
                (dataset_id,),
            )
        archived = client.post(f"/api/v1/test-data/datasets/{dataset_id}/generate")
        assert archived.status_code == 409
    finally:
        client.close()
        engine.dispose()
