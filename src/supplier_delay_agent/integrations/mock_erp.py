from importlib.resources import files
from pathlib import Path

from pydantic import TypeAdapter

from supplier_delay_agent.integrations.common import (
    RecordNotFoundError,
    load_records,
    validated_identifier,
)
from supplier_delay_agent.integrations.models import PurchaseOrder


class MockERPService:
    """Read-only purchase order lookup backed by deterministic JSON data."""

    def __init__(self, data_path: Path | None = None) -> None:
        path = data_path if data_path is not None else files("supplier_delay_agent").joinpath(
            "data", "mock_erp.json"
        )
        self._purchase_orders = load_records(
            path,
            TypeAdapter(list[PurchaseOrder]),
            "purchase_order_id",
        )

    def get_purchase_order(self, purchase_order_id: str) -> PurchaseOrder:
        purchase_order_id = validated_identifier(purchase_order_id, "purchase_order_id")
        try:
            return self._purchase_orders[purchase_order_id]
        except KeyError as exc:
            raise RecordNotFoundError(
                f"purchase order not found: {purchase_order_id}"
            ) from exc
