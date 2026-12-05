import json
from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from supplier_delay_agent.integrations.common import RecordNotFoundError
from supplier_delay_agent.integrations.mock_erp import MockERPService
from supplier_delay_agent.integrations.mock_inventory import MockInventoryService


def test_mock_erp_returns_purchase_order_and_material_lines() -> None:
    order = MockERPService().get_purchase_order("PO-1001")

    assert order.purchase_order_id == "PO-1001"
    assert order.original_delivery_date == date(2026, 12, 10)
    assert [line.material_id for line in order.materials] == [
        "MAT-STEEL-01",
        "MAT-RESIN-02",
    ]
    assert order.materials[0].quantity.value == Decimal("500")


def test_mock_inventory_returns_inventory_and_daily_consumption() -> None:
    service = MockInventoryService()

    assert service.get_inventory_level("MAT-STEEL-01").value == Decimal("240")
    assert service.get_inventory_level("MAT-STEEL-01").unit == "kg"
    assert service.get_daily_consumption("MAT-STEEL-01").value == Decimal("40")
    assert service.get_daily_consumption("MAT-STEEL-01").unit == "kg"


@pytest.mark.parametrize(
    ("lookup", "identifier"),
    [
        (lambda value: MockERPService().get_purchase_order(value), "PO-UNKNOWN"),
        (lambda value: MockInventoryService().get_inventory_level(value), "MAT-UNKNOWN"),
        (
            lambda value: MockInventoryService().get_daily_consumption(value),
            "MAT-UNKNOWN",
        ),
    ],
)
def test_missing_records_raise_explicit_error(lookup, identifier: str) -> None:
    with pytest.raises(RecordNotFoundError):
        lookup(identifier)


@pytest.mark.parametrize("identifier", ["", "  ", None, 123])
def test_invalid_identifiers_are_rejected(identifier) -> None:
    with pytest.raises(ValueError):
        MockERPService().get_purchase_order(identifier)

    with pytest.raises(ValueError):
        MockInventoryService().get_inventory_level(identifier)


def test_inventory_fixture_rejects_negative_quantity(tmp_path) -> None:
    path = tmp_path / "inventory.json"
    path.write_text(
        json.dumps(
            [
                {
                    "material_id": "MAT-INVALID",
                    "available": {"value": "-1", "unit": "kg"},
                    "daily_consumption": {"value": "2", "unit": "kg"},
                }
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError):
        MockInventoryService(path)


def test_inventory_fixture_rejects_mismatched_units(tmp_path) -> None:
    path = tmp_path / "inventory.json"
    path.write_text(
        json.dumps(
            [
                {
                    "material_id": "MAT-INVALID",
                    "available": {"value": "10", "unit": "kg"},
                    "daily_consumption": {"value": "2", "unit": "g"},
                }
            ]
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValidationError, match="units must match"):
        MockInventoryService(path)


def test_duplicate_purchase_order_ids_are_rejected(tmp_path) -> None:
    path = tmp_path / "erp.json"
    record = {
        "purchase_order_id": "PO-DUP",
        "original_delivery_date": "2026-12-10",
        "materials": [
            {"material_id": "MAT-01", "quantity": {"value": "1", "unit": "kg"}}
        ],
    }
    path.write_text(json.dumps([record, record]), encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate purchase_order_id"):
        MockERPService(path)
