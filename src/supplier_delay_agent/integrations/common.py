import json
from importlib.resources.abc import Traversable
from typing import TypeVar

from pydantic import BaseModel, TypeAdapter

Record = TypeVar("Record", bound=BaseModel)


class RecordNotFoundError(LookupError):
    """Raised when a requested record is not present in the mock system."""


def validated_identifier(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def load_records(
    path: Traversable,
    adapter: TypeAdapter[list[Record]],
    key: str,
) -> dict[str, Record]:
    records = adapter.validate_python(json.loads(path.read_text(encoding="utf-8")))
    indexed: dict[str, Record] = {}
    for record in records:
        record_id = getattr(record, key)
        if record_id in indexed:
            raise ValueError(f"duplicate {key}: {record_id}")
        indexed[record_id] = record
    return indexed
