"""Deterministic inventory impact calculations.

Inventory is measured at the start of the assessment date. Constant daily
consumption occurs at the end of each calendar day, starting on the assessment
date. A revised delivery is assumed to become usable at the end of its stated
date, so the demand horizon includes both endpoint dates.
"""

from datetime import date, timedelta
from decimal import Decimal, ROUND_FLOOR
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator

from supplier_delay_agent.integrations.models import Quantity


class RiskClassification(StrEnum):
    CRITICAL = "critical"
    NON_CRITICAL = "non-critical"
    INSUFFICIENT_INFORMATION = "insufficient information"


class InventoryImpactInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assessment_date: date | None = None
    original_delivery_date: date | None = None
    revised_delivery_date: date | None = None
    available_inventory: Quantity | None = None
    daily_consumption: Quantity | None = None


class CalculationDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")

    available_inventory: Quantity | None
    daily_consumption: Quantity | None
    inventory_coverage_days: Decimal | None
    no_stockout_projected: bool | None
    demand_days: int | None
    projected_demand: Quantity | None
    calculation_method: str
    assumptions: list[str]
    missing_information: list[str]
    rationale: str


class InventoryImpactResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    inventory_exhaustion_date: date | None
    projected_shortage_quantity: Quantity | None
    risk_classification: RiskClassification
    calculation_details: CalculationDetails


_ASSUMPTIONS = [
    "Available inventory is measured at the start of the assessment date.",
    "Daily consumption is constant and occurs at the end of each calendar day, starting on the assessment date.",
    "The revised delivery becomes usable at the end of its stated date; both the assessment and revised delivery dates are included in projected demand.",
    "No other receipts, demand changes, or production scheduling effects are modeled.",
]


def calculate_inventory_impact(
    assessment: InventoryImpactInput | dict[str, object],
) -> InventoryImpactResult:
    """Calculate stockout timing, projected shortage, and deterministic risk."""
    data = InventoryImpactInput.model_validate(assessment)
    missing: list[str] = []
    if data.assessment_date is None:
        missing.append("assessment_date")
    if data.original_delivery_date is None:
        missing.append("original_delivery_date")
    if data.revised_delivery_date is None:
        missing.append("revised_delivery_date")
    if data.available_inventory is None:
        missing.append("available_inventory")
    if data.daily_consumption is None:
        missing.append("daily_consumption")

    available = data.available_inventory
    consumption = data.daily_consumption
    units_compatible = (
        available is not None
        and consumption is not None
        and available.unit == consumption.unit
    )
    if available is not None and consumption is not None and not units_compatible:
        missing.append("inventory and daily consumption units do not match")

    coverage: Decimal | None = None
    no_stockout_projected: bool | None = None
    if units_compatible and available is not None and consumption is not None:
        if consumption.value > 0:
            coverage = available.value / consumption.value
            no_stockout_projected = False
        else:
            no_stockout_projected = True

    exhaustion_date: date | None = None
    if (
        data.assessment_date is not None
        and coverage is not None
    ):
        whole_coverage_days = int(coverage.to_integral_value(rounding=ROUND_FLOOR))
        exhaustion_date = data.assessment_date + timedelta(days=whole_coverage_days)

    demand_days: int | None = None
    projected_demand: Quantity | None = None
    shortage: Quantity | None = None
    valid_horizon = (
        data.assessment_date is not None
        and data.revised_delivery_date is not None
        and data.revised_delivery_date >= data.assessment_date
    )
    if (
        data.revised_delivery_date is not None
        and data.assessment_date is not None
        and data.revised_delivery_date < data.assessment_date
    ):
        missing.append("revised_delivery_date precedes assessment_date")

    if (
        valid_horizon
        and units_compatible
        and available is not None
        and consumption is not None
    ):
        demand_days = (data.revised_delivery_date - data.assessment_date).days + 1
        demand_value = consumption.value * demand_days
        projected_demand = Quantity(value=demand_value, unit=consumption.unit)
        shortage = Quantity(
            value=max(Decimal(0), demand_value - available.value),
            unit=available.unit,
        )

    required_inputs_present = not missing
    if not required_inputs_present:
        classification = RiskClassification.INSUFFICIENT_INFORMATION
        rationale = "Required assessment information is missing or incompatible."
    elif data.revised_delivery_date <= data.original_delivery_date:
        classification = RiskClassification.NON_CRITICAL
        rationale = "No supplier delivery delay was identified."
    elif exhaustion_date is not None and exhaustion_date <= data.revised_delivery_date:
        classification = RiskClassification.CRITICAL
        rationale = "Projected inventory exhaustion is on or before revised delivery."
    else:
        classification = RiskClassification.NON_CRITICAL
        rationale = "Projected inventory lasts beyond revised delivery or consumption is zero."

    return InventoryImpactResult(
        inventory_exhaustion_date=exhaustion_date,
        projected_shortage_quantity=shortage,
        risk_classification=classification,
        calculation_details=CalculationDetails(
            available_inventory=available,
            daily_consumption=consumption,
            inventory_coverage_days=coverage,
            no_stockout_projected=no_stockout_projected,
            demand_days=demand_days,
            projected_demand=projected_demand,
            calculation_method=(
                "coverage_days = available_inventory / daily_consumption; "
                "exhaustion_date = assessment_date + floor(coverage_days); "
                "demand_days = (revised_delivery_date - assessment_date).days + 1; "
                "shortage = max(0, daily_consumption * demand_days - available_inventory)"
            ),
            assumptions=_ASSUMPTIONS,
            missing_information=missing,
            rationale=rationale,
        ),
    )


def aggregate_risk_classification(
    classifications: list[RiskClassification],
) -> RiskClassification:
    """Combine material results using the documented order-level precedence."""
    if not classifications:
        return RiskClassification.INSUFFICIENT_INFORMATION
    if RiskClassification.CRITICAL in classifications:
        return RiskClassification.CRITICAL
    if RiskClassification.INSUFFICIENT_INFORMATION in classifications:
        return RiskClassification.INSUFFICIENT_INFORMATION
    return RiskClassification.NON_CRITICAL
