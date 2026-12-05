from datetime import date

import pytest

from supplier_delay_agent.business_rules import RiskClassification
from supplier_delay_agent.graph import (
    AssessmentContext,
    build_assessment_graph,
)
from supplier_delay_agent.integrations.email_extractor import EmailExtractor
from supplier_delay_agent.integrations.mock_erp import MockERPService
from supplier_delay_agent.integrations.mock_inventory import MockInventoryService
from supplier_delay_agent.integrations.models import (
    PurchaseOrder,
    PurchaseOrderLine,
    Quantity,
)


class FakeStructuredRunnable:
    def __init__(self, response: object) -> None:
        self.response = response

    def invoke(self, messages):
        return self.response


class FakeChatModel:
    def __init__(self, response: object) -> None:
        self.response = response

    def with_structured_output(self, schema):
        return FakeStructuredRunnable(self.response)


def found(value: object, quote: str) -> dict[str, object]:
    return {"status": "found", "value": value, "supporting_text": [quote]}


def extraction_response(
    email: str,
    *,
    purchase_order_id: str = "PO-1001",
    revised_date: str | None = "2026-12-15",
    reason: str | None = "port congestion",
) -> dict[str, object]:
    return {
        "purchase_order_id": found(purchase_order_id, purchase_order_id),
        "revised_delivery_date": (
            found(revised_date, "December 15, 2026")
            if revised_date is not None
            else {"status": "missing", "value": None}
        ),
        "delay_reason": (
            found(reason, reason)
            if reason is not None
            else {"status": "missing", "value": None}
        ),
    }


def context(
    email: str,
    *,
    response: dict[str, object] | None = None,
    erp=None,
    inventory=None,
) -> AssessmentContext:
    return AssessmentContext(
        extractor=EmailExtractor(
            FakeChatModel(response or extraction_response(email))
        ),
        erp=erp or MockERPService(),
        inventory=inventory or MockInventoryService(),
    )


def invoke(email: str, assessment_context: AssessmentContext, assessment_date=None):
    return build_assessment_graph().invoke(
        {
            "email_text": email,
            "assessment_date": assessment_date,
        },
        context=assessment_context,
    )["assessment"]


def test_complete_flow_retrieves_order_inventory_and_assesses_materials() -> None:
    email = (
        "PO-1001 will now arrive on December 15, 2026 due to port congestion."
    )

    result = invoke(
        email,
        context(email),
        assessment_date=date(2026, 12, 1),
    )

    assert result.purchase_order.purchase_order_id == "PO-1001"
    assert [item.material_id for item in result.material_assessments] == [
        "MAT-STEEL-01",
        "MAT-RESIN-02",
    ]
    assert all(
        item.risk_classification == RiskClassification.CRITICAL
        for item in result.material_assessments
    )
    assert result.material_assessments[0].inventory_impact.inventory_exhaustion_date == (
        date(2026, 12, 7)
    )
    assert result.material_assessments[0].inventory_impact.projected_shortage_quantity.value == 360
    assert result.overall_classification == RiskClassification.CRITICAL
    assert result.missing_information == []


def test_missing_or_ambiguous_po_skips_retrieval_and_returns_insufficient() -> None:
    email = "PO-1001 or PO-1002 may be affected."

    class ERPMustNotBeCalled:
        def get_purchase_order(self, purchase_order_id):
            raise AssertionError("ERP must not be called for ambiguous PO ID")

    response = {
        "purchase_order_id": {
            "status": "ambiguous",
            "value": None,
            "supporting_text": ["PO-1001 or PO-1002"],
        },
        "revised_delivery_date": {"status": "missing", "value": None},
        "delay_reason": {"status": "missing", "value": None},
    }
    result = invoke(
        email,
        context(email, response=response, erp=ERPMustNotBeCalled()),
        assessment_date=date(2026, 12, 1),
    )

    assert result.purchase_order is None
    assert result.material_assessments == []
    assert result.overall_classification == RiskClassification.INSUFFICIENT_INFORMATION
    assert "purchase_order_id is ambiguous" in result.missing_information


def test_missing_purchase_order_record_is_explicit() -> None:
    email = "PO-4040 will arrive on December 15, 2026 due to port congestion."
    response = extraction_response(email, purchase_order_id="PO-4040")

    result = invoke(
        email,
        context(email, response=response),
        assessment_date=date(2026, 12, 1),
    )

    assert result.purchase_order is None
    assert result.overall_classification == RiskClassification.INSUFFICIENT_INFORMATION
    assert "purchase order not found: PO-4040" in result.missing_information


def test_missing_inventory_is_retained_and_critical_material_takes_precedence() -> None:
    email = (
        "PO-1001 will now arrive on December 15, 2026 due to port congestion."
    )
    purchase_order = PurchaseOrder(
        purchase_order_id="PO-1001",
        original_delivery_date=date(2026, 12, 10),
        materials=[
            PurchaseOrderLine(
                material_id="MAT-STEEL-01",
                quantity=Quantity(value=500, unit="kg"),
            ),
            PurchaseOrderLine(
                material_id="MAT-MISSING",
                quantity=Quantity(value=10, unit="kg"),
            ),
        ],
    )

    class StaticERP:
        def get_purchase_order(self, purchase_order_id):
            return purchase_order

    result = invoke(
        email,
        context(email, erp=StaticERP()),
        assessment_date=date(2026, 12, 1),
    )

    missing_material = result.material_assessments[1]
    assert missing_material.inventory_level is None
    assert missing_material.risk_classification == RiskClassification.INSUFFICIENT_INFORMATION
    assert any("material not found: MAT-MISSING" in item for item in result.missing_information)
    assert result.overall_classification == RiskClassification.CRITICAL


def test_missing_delay_reason_makes_material_assessment_insufficient() -> None:
    email = "PO-1001 will now arrive on December 15, 2026."
    response = extraction_response(email, reason=None)

    result = invoke(
        email,
        context(email, response=response),
        assessment_date=date(2026, 12, 1),
    )

    assert result.material_assessments[0].inventory_impact.risk_classification == (
        RiskClassification.CRITICAL
    )
    assert result.material_assessments[0].risk_classification == (
        RiskClassification.INSUFFICIENT_INFORMATION
    )
    assert result.overall_classification == RiskClassification.INSUFFICIENT_INFORMATION
    assert "delay_reason is missing" in result.missing_information


def test_unexpected_integration_failure_is_surfaced() -> None:
    email = "PO-1001 will now arrive on December 15, 2026 due to port congestion."

    class FailingERP:
        def get_purchase_order(self, purchase_order_id):
            raise RuntimeError("ERP unavailable")

    with pytest.raises(RuntimeError, match="ERP unavailable"):
        invoke(
            email,
            context(email, erp=FailingERP()),
            assessment_date=date(2026, 12, 1),
        )


def test_invalid_assessment_date_is_rejected() -> None:
    email = "PO-1001 will now arrive on December 15, 2026 due to port congestion."

    with pytest.raises(ValueError):
        invoke(email, context(email), assessment_date="not-a-date")
