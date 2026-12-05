"""LangGraph orchestration for supplier delivery delay assessments."""

from dataclasses import dataclass
from datetime import date
from typing import NotRequired, Protocol, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from pydantic import BaseModel, ConfigDict, ValidationError

from supplier_delay_agent.business_rules import (
    InventoryImpactInput,
    InventoryImpactResult,
    RiskClassification,
    aggregate_risk_classification,
    calculate_inventory_impact,
)
from supplier_delay_agent.integrations.common import RecordNotFoundError
from supplier_delay_agent.integrations.email_extractor import (
    EmailExtraction,
    EmailInput,
    ExtractionStatus,
)
from supplier_delay_agent.integrations.mock_erp import MockERPService
from supplier_delay_agent.integrations.mock_inventory import MockInventoryService
from supplier_delay_agent.integrations.models import (
    MaterialInventory,
    PurchaseOrder,
    PurchaseOrderLine,
    Quantity,
)


class Extractor(Protocol):
    def extract(self, email_text: str) -> EmailExtraction: ...


class ERP(Protocol):
    def get_purchase_order(self, purchase_order_id: str) -> PurchaseOrder: ...


class Inventory(Protocol):
    def get_inventory_level(self, material_id: str) -> Quantity: ...

    def get_daily_consumption(self, material_id: str) -> Quantity: ...


@dataclass
class AssessmentContext:
    extractor: Extractor
    erp: ERP
    inventory: Inventory


class AssessmentState(TypedDict):
    email_text: str
    assessment_date: NotRequired[date | None]
    extraction: NotRequired[EmailExtraction]
    purchase_order: NotRequired[PurchaseOrder | None]
    inventory_by_material: NotRequired[dict[str, MaterialInventory | None]]
    missing_information: NotRequired[list[str]]
    assessment: NotRequired["RiskAssessment"]


class MaterialRiskAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    material_id: str
    purchase_order_quantity: Quantity
    inventory_level: Quantity | None
    daily_consumption: Quantity | None
    inventory_impact: InventoryImpactResult
    risk_classification: RiskClassification
    missing_information: list[str]
    classification_rationale: str


class RiskAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assessment_date: date
    extraction: EmailExtraction
    purchase_order: PurchaseOrder | None
    material_assessments: list[MaterialRiskAssessment]
    overall_classification: RiskClassification
    missing_information: list[str]


class AssessmentRequest(EmailInput):
    assessment_date: date | None = None


def _prepare_input(state: AssessmentState) -> dict[str, object]:
    request = AssessmentRequest.model_validate(
        {
            "email_text": state["email_text"],
            "assessment_date": state.get("assessment_date"),
        }
    )
    return {
        "email_text": request.email_text,
        "assessment_date": request.assessment_date or date.today(),
    }


def _extract_email(
    state: AssessmentState,
    runtime: Runtime[AssessmentContext],
) -> dict[str, EmailExtraction]:
    extraction = runtime.context.extractor.extract(state["email_text"])
    return {"extraction": extraction}


def _validate_extraction(state: AssessmentState) -> dict[str, EmailExtraction]:
    return {"extraction": EmailExtraction.model_validate(state["extraction"])}


def _route_after_extraction(state: AssessmentState) -> str:
    extraction = state["extraction"]
    if (
        extraction.purchase_order_id.status == ExtractionStatus.FOUND
        and extraction.purchase_order_id.value
    ):
        return "retrieve"
    return "assess"


def _retrieve_purchase_order(
    state: AssessmentState,
    runtime: Runtime[AssessmentContext],
) -> dict[str, object]:
    purchase_order_id = state["extraction"].purchase_order_id.value
    if not purchase_order_id:
        return {
            "purchase_order": None,
            "missing_information": ["purchase_order_id is unavailable"],
        }
    try:
        purchase_order = PurchaseOrder.model_validate(
            runtime.context.erp.get_purchase_order(purchase_order_id)
        )
        return {"purchase_order": purchase_order}
    except RecordNotFoundError as exc:
        return {
            "purchase_order": None,
            "missing_information": [str(exc)],
        }
    except ValidationError as exc:
        return {
            "purchase_order": None,
            "missing_information": [f"invalid purchase order record: {exc}"],
        }


def _route_after_purchase_order(state: AssessmentState) -> str:
    if state.get("purchase_order") is None:
        return "assess"
    return "retrieve_inventory"


def _retrieve_inventory(
    state: AssessmentState,
    runtime: Runtime[AssessmentContext],
) -> dict[str, object]:
    purchase_order = state["purchase_order"]
    if purchase_order is None:
        return {"inventory_by_material": {}}

    inventory_by_material: dict[str, MaterialInventory | None] = {}
    missing_information: list[str] = []
    for line in purchase_order.materials:
        try:
            inventory_by_material[line.material_id] = MaterialInventory(
                material_id=line.material_id,
                available=runtime.context.inventory.get_inventory_level(line.material_id),
                daily_consumption=runtime.context.inventory.get_daily_consumption(
                    line.material_id
                ),
            )
        except RecordNotFoundError as exc:
            inventory_by_material[line.material_id] = None
            missing_information.append(f"{line.material_id}: {exc}")
        except ValidationError as exc:
            inventory_by_material[line.material_id] = None
            missing_information.append(
                f"{line.material_id}: invalid inventory or consumption record: {exc}"
            )

    return {
        "inventory_by_material": inventory_by_material,
        "missing_information": missing_information,
    }


def _assessment_missing_information(
    extraction: EmailExtraction,
    prior_missing_information: list[str],
) -> list[str]:
    missing = list(prior_missing_information)
    for field_name in (
        "purchase_order_id",
        "revised_delivery_date",
        "delay_reason",
    ):
        fact = getattr(extraction, field_name)
        if fact.status != ExtractionStatus.FOUND:
            missing.append(f"{field_name} is {fact.status.value}")
    return list(dict.fromkeys(missing))


def _assess(
    state: AssessmentState,
) -> dict[str, RiskAssessment]:
    extraction = state["extraction"]
    purchase_order = state.get("purchase_order")
    assessment_date = state["assessment_date"]
    missing_information = _assessment_missing_information(
        extraction,
        state.get("missing_information", []),
    )
    material_assessments: list[MaterialRiskAssessment] = []

    if purchase_order is not None:
        inventory_by_material = state.get("inventory_by_material", {})
        for line in purchase_order.materials:
            material_inventory = inventory_by_material.get(line.material_id)
            revised_delivery_date = extraction.revised_delivery_date.value
            impact = calculate_inventory_impact(
                InventoryImpactInput(
                    assessment_date=assessment_date,
                    original_delivery_date=purchase_order.original_delivery_date,
                    revised_delivery_date=revised_delivery_date,
                    available_inventory=(
                        material_inventory.available
                        if material_inventory is not None
                        else None
                    ),
                    daily_consumption=(
                        material_inventory.daily_consumption
                        if material_inventory is not None
                        else None
                    ),
                )
            )
            material_missing = list(impact.calculation_details.missing_information)
            if extraction.delay_reason.status != ExtractionStatus.FOUND:
                material_missing.append("delay_reason is unavailable")
            material_missing = list(dict.fromkeys(material_missing))
            classification = (
                RiskClassification.INSUFFICIENT_INFORMATION
                if material_missing
                else impact.risk_classification
            )
            material_assessments.append(
                MaterialRiskAssessment(
                    material_id=line.material_id,
                    purchase_order_quantity=line.quantity,
                    inventory_level=(
                        material_inventory.available
                        if material_inventory is not None
                        else None
                    ),
                    daily_consumption=(
                        material_inventory.daily_consumption
                        if material_inventory is not None
                        else None
                    ),
                    inventory_impact=impact,
                    risk_classification=classification,
                    missing_information=material_missing,
                    classification_rationale=(
                        "Required extracted or inventory information is missing or "
                        "invalid."
                        if material_missing
                        else impact.calculation_details.rationale
                    ),
                )
            )
            missing_information.extend(
                f"{line.material_id}: {item}" for item in material_missing
            )

    overall = aggregate_risk_classification(
        [material.risk_classification for material in material_assessments]
    )
    if not material_assessments and missing_information:
        overall = RiskClassification.INSUFFICIENT_INFORMATION

    return {
        "assessment": RiskAssessment(
            assessment_date=assessment_date,
            extraction=extraction,
            purchase_order=purchase_order,
            material_assessments=material_assessments,
            overall_classification=overall,
            missing_information=list(dict.fromkeys(missing_information)),
        )
    }


def build_assessment_graph():
    """Build the reusable graph; integrations and model are supplied as context."""
    builder = StateGraph(AssessmentState, context_schema=AssessmentContext)
    builder.add_node("prepare_input", _prepare_input)
    builder.add_node("extract_email", _extract_email)
    builder.add_node("validate_extraction", _validate_extraction)
    builder.add_node("retrieve_purchase_order", _retrieve_purchase_order)
    builder.add_node("retrieve_inventory", _retrieve_inventory)
    builder.add_node("assess", _assess)

    builder.add_edge(START, "prepare_input")
    builder.add_edge("prepare_input", "extract_email")
    builder.add_edge("extract_email", "validate_extraction")
    builder.add_conditional_edges(
        "validate_extraction",
        _route_after_extraction,
        {"retrieve": "retrieve_purchase_order", "assess": "assess"},
    )
    builder.add_conditional_edges(
        "retrieve_purchase_order",
        _route_after_purchase_order,
        {"retrieve_inventory": "retrieve_inventory", "assess": "assess"},
    )
    builder.add_edge("retrieve_inventory", "assess")
    builder.add_edge("assess", END)
    return builder.compile()
