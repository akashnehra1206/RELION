import pytest

from relion_api.contracts.test_data_factory import (
    TestDataFieldDefinition,
    TestDataFieldType,
    TestDataSetCreateRequest,
)
from relion_api.db.models import TestDataRecord, TestDataSet


def _request(**overrides):
    payload = {
        "project_slug": "checkout",
        "name": "Checkout customers",
        "framework": "playwright_typescript",
        "fields": [
            {"name": "email", "type": "email"},
            {"name": "country", "type": "enum", "options": ["IN", "GB"]},
            {"name": "active", "type": "boolean", "required": False},
        ],
        "target_record_count": 25,
        "seed": 42,
        "tags": ["checkout", "smoke"],
    }
    payload.update(overrides)
    return payload


def test_dataset_contract_normalizes_optional_text_and_tags():
    request = TestDataSetCreateRequest(
        **_request(description="  synthetic customer data  ", tags=[" smoke ", "checkout", "smoke"])
    )
    assert request.description == "synthetic customer data"
    assert request.tags == ["smoke", "checkout"]
    assert request.target_record_count == 25
    assert request.fields[1].options == ["IN", "GB"]


def test_dataset_contract_rejects_duplicate_field_names():
    payload = _request(fields=[
        {"name": "email", "type": "email"},
        {"name": "email", "type": "string"},
    ])
    with pytest.raises(ValueError, match="field names must be unique"):
        TestDataSetCreateRequest(**payload)


def test_dataset_contract_rejects_invalid_enum_options():
    with pytest.raises(ValueError, match="enum fields require"):
        TestDataFieldDefinition(name="country", type=TestDataFieldType.ENUM)


def test_dataset_contract_rejects_options_for_non_enum_fields():
    with pytest.raises(ValueError, match="only supported for enum"):
        TestDataFieldDefinition(name="email", type=TestDataFieldType.EMAIL, options=["a@example.test"])


def test_dataset_contract_bounds_target_record_count():
    with pytest.raises(ValueError):
        TestDataSetCreateRequest(**_request(target_record_count=10001))


def test_dataset_contract_rejects_blank_dataset_name():
    with pytest.raises(ValueError, match="non-whitespace"):
        TestDataSetCreateRequest(**_request(name="   "))


def test_dataset_model_has_project_scope_and_record_integrity_constraints():
    dataset_constraints = {constraint.name for constraint in TestDataSet.__table__.constraints}
    record_constraints = {constraint.name for constraint in TestDataRecord.__table__.constraints}
    assert "uq_test_data_set_project_name" in dataset_constraints
    assert "ck_test_data_set_target_count_positive" in dataset_constraints
    assert "uq_test_data_record_dataset_index" in record_constraints
    assert "ck_test_data_record_index_nonnegative" in record_constraints
    assert TestDataSet.__table__.c.project_id.foreign_keys
    assert TestDataRecord.__table__.c.dataset_id.foreign_keys
