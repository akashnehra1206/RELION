import pytest

from relion_api.contracts.test_data_factory import TestDataFieldDefinition, TestDataSetCreateRequest
from relion_api.services.test_data_factory import DATA_CLASS, DATA_ORIGIN, generate_dataset


def _fields():
    return [
        TestDataFieldDefinition(name="username", type="string", min_length=10, max_length=12),
        TestDataFieldDefinition(name="email", type="email", max_length=40),
        TestDataFieldDefinition(name="age", type="integer", minimum=18, maximum=65),
        TestDataFieldDefinition(name="score", type="number", minimum=0.25, maximum=9.75),
        TestDataFieldDefinition(name="active", type="boolean"),
        TestDataFieldDefinition(name="created_date", type="date"),
        TestDataFieldDefinition(name="created_at", type="datetime"),
        TestDataFieldDefinition(name="external_id", type="uuid"),
        TestDataFieldDefinition(name="country", type="enum", options=["IN", "GB", "US"]),
        TestDataFieldDefinition(name="nickname", type="string", required=False),
    ]


def test_generation_is_deterministic_for_same_seed():
    first = generate_dataset(_fields(), 20, seed=12345)
    second = generate_dataset(_fields(), 20, seed=12345)
    assert first.records == second.records
    assert first.seed == second.seed == 12345


def test_generation_changes_when_seed_changes():
    first = generate_dataset(_fields(), 10, seed=1)
    second = generate_dataset(_fields(), 10, seed=2)
    assert first.records != second.records


def test_generation_respects_field_types_and_constraints():
    result = generate_dataset(_fields(), 100, seed=7)
    for record in result.records:
        assert 10 <= len(record["username"]) <= 12
        assert record["email"].endswith("@example.test")
        assert len(record["email"]) <= 40
        assert 18 <= record["age"] <= 65
        assert 0.25 <= record["score"] <= 9.75
        assert isinstance(record["active"], bool)
        assert record["country"] in {"IN", "GB", "US"}
        assert record["created_date"].startswith(("202", "203"))
        assert record["created_at"].endswith("Z")
        assert len(record["external_id"]) == 36
        assert record["nickname"] is None or isinstance(record["nickname"], str)


def test_generation_respects_short_and_long_string_bounds():
    fields = [
        TestDataFieldDefinition(name="short", type="string", max_length=4),
        TestDataFieldDefinition(name="long", type="string", min_length=30),
    ]
    records = generate_dataset(fields, 30, seed=12).records
    assert all(len(record["short"]) <= 4 for record in records)
    assert all(len(record["long"]) >= 30 for record in records)


def test_generation_provenance_is_explicit_and_separate():
    result = generate_dataset(_fields(), 3, seed=99)
    assert result.provenance == {
        "data_class": DATA_CLASS,
        "data_origin": DATA_ORIGIN,
        "generator_version": "1.0.0",
        "seed": 99,
        "record_count": 3,
    }
    assert result.provenance["data_class"] == "synthetic"


def test_generation_without_seed_returns_replayable_seed():
    result = generate_dataset(_fields(), 5)
    replay = generate_dataset(_fields(), 5, seed=result.seed)
    assert result.records == replay.records


def test_generation_rejects_invalid_record_count_and_duplicate_fields():
    with pytest.raises(ValueError, match="record_count"):
        generate_dataset(_fields(), 0, seed=1)
    duplicate_fields = [
        TestDataFieldDefinition(name="same", type="string"),
        TestDataFieldDefinition(name="same", type="integer"),
    ]
    with pytest.raises(ValueError, match="unique"):
        generate_dataset(duplicate_fields, 1, seed=1)


def test_contract_rejects_constraints_for_wrong_field_types():
    with pytest.raises(ValueError, match="numeric fields"):
        TestDataFieldDefinition(name="flag", type="boolean", minimum=0)
    with pytest.raises(ValueError, match="string and email"):
        TestDataFieldDefinition(name="age", type="integer", min_length=1)
    with pytest.raises(ValueError, match="minimum cannot be greater"):
        TestDataFieldDefinition(name="age", type="integer", minimum=10, maximum=2)
    with pytest.raises(ValueError, match="whole-number"):
        TestDataFieldDefinition(name="age", type="integer", minimum=1.5)


def test_dataset_request_accepts_generation_constraints():
    request = TestDataSetCreateRequest(
        project_slug="checkout",
        name="Checkout synthetic users",
        framework="playwright_typescript",
        fields=[
            {"name": "age", "type": "integer", "minimum": 18, "maximum": 65},
            {"name": "email", "type": "email", "max_length": 40},
        ],
    )
    assert request.fields[0].minimum == 18
    assert request.fields[1].max_length == 40
