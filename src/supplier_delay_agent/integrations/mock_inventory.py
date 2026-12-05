from importlib.resources import files
from pathlib import Path

from pydantic import TypeAdapter

from supplier_delay_agent.integrations.common import (
    RecordNotFoundError,
    load_records,
    validated_identifier,
)
from supplier_delay_agent.integrations.models import MaterialInventory, Quantity


class MockInventoryService:
    """Read-only inventory and daily consumption lookup backed by JSON data."""

    def __init__(self, data_path: Path | None = None) -> None:
        path = data_path if data_path is not None else files("supplier_delay_agent").joinpath(
            "data", "mock_inventory.json"
        )
        self._materials = load_records(
            path,
            TypeAdapter(list[MaterialInventory]),
            "material_id",
        )

    def get_inventory_level(self, material_id: str) -> Quantity:
        record = self._get_material(material_id)
        return record.available

    def get_daily_consumption(self, material_id: str) -> Quantity:
        record = self._get_material(material_id)
        return record.daily_consumption

    def _get_material(self, material_id: str) -> MaterialInventory:
        material_id = validated_identifier(material_id, "material_id")
        try:
            return self._materials[material_id]
        except KeyError as exc:
            raise RecordNotFoundError(f"material not found: {material_id}") from exc
