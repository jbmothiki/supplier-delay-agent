from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from supplier_delay_agent.business_rules import (
    InventoryImpactInput,
    RiskClassification,
    aggregate_risk_classification,
    calculate_inventory_impact,
)
from supplier_delay_agent.integrations.models import Quantity


ASSESSMENT_DATE = date(2026, 12, 1)


def assessment(
    *,
    inventory: str = "10",
    consumption: str = "2",
    original: date = date(2026, 12, 5),
    revised: date = date(2026, 12, 4),
    assessment_date: date = ASSESSMENT_DATE,
) -> InventoryImpactInput:
    return InventoryImpactInput(
        assessment_date=assessment_date,
        original_delivery_date=original,
        revised_delivery_date=revised,
        available_inventory=Quantity(value=inventory, unit="kg"),
        daily_consumption=Quantity(value=consumption, unit="kg"),
    )


def test_non_critical_when_inventory_outlasts_revised_delivery_date() -> None:
    result = calculate_inventory_impact(
        assessment(
            original=date(2026, 12, 2),
            revised=date(2026, 12, 5),
        )
    )

    assert result.inventory_exhaustion_date == date(2026, 12, 6)
    assert result.projected_shortage_quantity.value == Decimal("0")
    assert result.risk_classification == RiskClassification.NON_CRITICAL


def test_critical_when_shortage_occurs_before_revised_delivery() -> None:
    result = calculate_inventory_impact(
        assessment(
            inventory="4",
            original=date(2026, 12, 4),
            revised=date(2026, 12, 5),
        )
    )

    assert result.inventory_exhaustion_date == date(2026, 12, 3)
    assert result.projected_shortage_quantity.value == Decimal("6")
    assert result.risk_classification == RiskClassification.CRITICAL


def test_non_critical_when_inventory_outlasts_revised_delivery() -> None:
    result = calculate_inventory_impact(assessment(revised=date(2026, 12, 3)))

    assert result.inventory_exhaustion_date == date(2026, 12, 6)
    assert result.projected_shortage_quantity.value == Decimal("0")
    assert result.risk_classification == RiskClassification.NON_CRITICAL


def test_exhaustion_on_revised_date_is_critical() -> None:
    result = calculate_inventory_impact(
        assessment(
            inventory="6",
            consumption="2",
            original=date(2026, 12, 3),
            revised=date(2026, 12, 4),
        )
    )

    assert result.inventory_exhaustion_date == date(2026, 12, 4)
    assert result.risk_classification == RiskClassification.CRITICAL


def test_fractional_coverage_rounds_down_for_exhaustion_date() -> None:
    result = calculate_inventory_impact(
        assessment(
            inventory="5",
            consumption="2",
            original=date(2026, 12, 2),
            revised=date(2026, 12, 3),
        )
    )

    assert result.calculation_details.inventory_coverage_days == Decimal("2.5")
    assert result.inventory_exhaustion_date == date(2026, 12, 3)
    assert result.risk_classification == RiskClassification.CRITICAL


def test_zero_consumption_has_no_exhaustion_and_no_shortage() -> None:
    result = calculate_inventory_impact(
        assessment(consumption="0", revised=date(2026, 12, 10))
    )

    assert result.inventory_exhaustion_date is None
    assert result.projected_shortage_quantity.value == Decimal("0")
    assert result.calculation_details.no_stockout_projected is True
    assert result.risk_classification == RiskClassification.NON_CRITICAL


def test_missing_information_produces_insufficient_information() -> None:
    result = calculate_inventory_impact(
        InventoryImpactInput(
            assessment_date=ASSESSMENT_DATE,
            revised_delivery_date=date(2026, 12, 10),
            available_inventory=Quantity(value="20", unit="kg"),
            daily_consumption=Quantity(value="2", unit="kg"),
        )
    )

    assert result.inventory_exhaustion_date == date(2026, 12, 11)
    assert result.projected_shortage_quantity.value == Decimal("0")
    assert result.risk_classification == RiskClassification.INSUFFICIENT_INFORMATION
    assert result.calculation_details.missing_information == ["original_delivery_date"]


def test_incompatible_units_produce_insufficient_information() -> None:
    result = calculate_inventory_impact(
        InventoryImpactInput(
            assessment_date=ASSESSMENT_DATE,
            original_delivery_date=date(2026, 12, 5),
            revised_delivery_date=date(2026, 12, 10),
            available_inventory=Quantity(value="20", unit="kg"),
            daily_consumption=Quantity(value="2", unit="g"),
        )
    )

    assert result.inventory_exhaustion_date is None
    assert result.projected_shortage_quantity is None
    assert result.risk_classification == RiskClassification.INSUFFICIENT_INFORMATION
    assert "inventory and daily consumption units do not match" in (
        result.calculation_details.missing_information
    )


def test_revision_not_later_than_original_delivery_is_non_critical() -> None:
    result = calculate_inventory_impact(
        assessment(
            inventory="0",
            original=date(2026, 12, 5),
            revised=date(2026, 12, 5),
        )
    )

    assert result.risk_classification == RiskClassification.NON_CRITICAL
    assert result.calculation_details.rationale == "No supplier delivery delay was identified."


def test_revised_delivery_before_assessment_is_insufficient_information() -> None:
    result = calculate_inventory_impact(
        assessment(revised=date(2026, 11, 30))
    )

    assert result.projected_shortage_quantity is None
    assert result.risk_classification == RiskClassification.INSUFFICIENT_INFORMATION
    assert "revised_delivery_date precedes assessment_date" in (
        result.calculation_details.missing_information
    )


@pytest.mark.parametrize(
    "classifications, expected",
    [
        ([], RiskClassification.INSUFFICIENT_INFORMATION),
        (
            [RiskClassification.NON_CRITICAL, RiskClassification.CRITICAL],
            RiskClassification.CRITICAL,
        ),
        (
            [
                RiskClassification.NON_CRITICAL,
                RiskClassification.INSUFFICIENT_INFORMATION,
            ],
            RiskClassification.INSUFFICIENT_INFORMATION,
        ),
        ([RiskClassification.NON_CRITICAL], RiskClassification.NON_CRITICAL),
    ],
)
def test_aggregate_classification_precedence(classifications, expected) -> None:
    assert aggregate_risk_classification(classifications) == expected


def test_negative_quantity_is_rejected_as_invalid_input() -> None:
    with pytest.raises(ValidationError):
        Quantity(value="-1", unit="kg")
