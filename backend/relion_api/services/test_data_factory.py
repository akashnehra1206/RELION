"""Deterministic synthetic record generation for RELION Test Data Factory.

This module only generates in-memory data. It does not read execution reports,
benchmark fixtures, customer datasets, or external data providers.
"""
from __future__ import annotations

import random
import secrets
import string
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

from relion_api.contracts.test_data_factory import TestDataFieldDefinition, TestDataFieldType

GENERATOR_VERSION = "1.0.0"
DATA_CLASS = "synthetic"
DATA_ORIGIN = "relion_test_data_factory"


@dataclass(frozen=True)
class GeneratedDataset:
    records: list[dict[str, Any]]
    seed: int
    provenance: dict[str, Any]


def generate_dataset(
    fields: list[TestDataFieldDefinition],
    record_count: int,
    seed: int | None = None,
) -> GeneratedDataset:
    """Generate validated synthetic records with reproducible output for a given seed."""
    if not fields:
        raise ValueError("at least one field definition is required")
    if not 1 <= record_count <= 10000:
        raise ValueError("record_count must be between 1 and 10000")
    names = [field.name for field in fields]
    if len(names) != len(set(names)):
        raise ValueError("field names must be unique")

    effective_seed = seed if seed is not None else secrets.randbits(64)
    rng = random.Random(effective_seed)
    records = [
        {field.name: _generate_value(field, rng) for field in fields}
        for _ in range(record_count)
    ]
    return GeneratedDataset(
        records=records,
        seed=effective_seed,
        provenance={
            "data_class": DATA_CLASS,
            "data_origin": DATA_ORIGIN,
            "generator_version": GENERATOR_VERSION,
            "seed": effective_seed,
            "record_count": record_count,
        },
    )


def _generate_value(field: TestDataFieldDefinition, rng: random.Random) -> Any:
    if not field.required and rng.random() < 0.15:
        return None

    field_type = field.type
    if field_type == TestDataFieldType.STRING:
        min_length = field.min_length if field.min_length is not None else min(8, field.max_length or 24)
        max_length = field.max_length if field.max_length is not None else max(24, min_length)
        return _random_text(rng, min_length, max_length)
    if field_type == TestDataFieldType.EMAIL:
        return _email(rng, field.max_length)
    if field_type == TestDataFieldType.INTEGER:
        low = int(field.minimum) if field.minimum is not None else 0
        high = int(field.maximum) if field.maximum is not None else 100
        if field.minimum is not None and not float(field.minimum).is_integer():
            raise ValueError(f"integer field {field.name!r} requires an integer minimum")
        if field.maximum is not None and not float(field.maximum).is_integer():
            raise ValueError(f"integer field {field.name!r} requires an integer maximum")
        return rng.randint(low, high)
    if field_type == TestDataFieldType.NUMBER:
        low = float(field.minimum) if field.minimum is not None else 0.0
        high = float(field.maximum) if field.maximum is not None else 100.0
        return round(rng.uniform(low, high), 4)
    if field_type == TestDataFieldType.BOOLEAN:
        return bool(rng.getrandbits(1))
    if field_type == TestDataFieldType.DATE:
        start = date(2020, 1, 1)
        return (start + timedelta(days=rng.randint(0, 3652))).isoformat()
    if field_type == TestDataFieldType.DATETIME:
        start = datetime(2020, 1, 1, tzinfo=UTC)
        value = start + timedelta(seconds=rng.randint(0, 315532800))
        return value.isoformat().replace("+00:00", "Z")
    if field_type == TestDataFieldType.UUID:
        return str(UUID(int=rng.getrandbits(128), version=4))
    if field_type == TestDataFieldType.ENUM:
        return rng.choice(field.options)
    raise ValueError(f"unsupported field type: {field_type}")


def _random_text(rng: random.Random, min_length: int, max_length: int) -> str:
    if min_length > max_length:
        raise ValueError("min_length cannot be greater than max_length")
    length = rng.randint(min_length, max_length)
    alphabet = string.ascii_lowercase + string.digits
    return "".join(rng.choice(alphabet) for _ in range(length))


def _email(rng: random.Random, max_length: int | None) -> str:
    suffix = "@example.test"
    available = (max_length or 254) - len(suffix)
    if available < 5:
        raise ValueError("email max_length must leave room for a local part and domain")
    local_length = rng.randint(5, min(20, available))
    alphabet = string.ascii_lowercase + string.digits
    local = "".join(rng.choice(alphabet) for _ in range(local_length))
    return f"{local}{suffix}"
