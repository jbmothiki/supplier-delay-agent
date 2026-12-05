"""Opt-in end-to-end risk evaluations based on existing synthetic tests."""

import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

if os.environ.get("RUN_DEEPEVAL") != "1":
    pytest.skip("set RUN_DEEPEVAL=1 to run live DeepEval tests", allow_module_level=True)

from deepeval import assert_test
from deepeval.dataset import EvaluationDataset, Golden
from deepeval.integrations.langchain import CallbackHandler

from supplier_delay_agent.config import LLMSettings, create_chat_model
from supplier_delay_agent.graph import AssessmentContext, build_assessment_graph
from supplier_delay_agent.integrations.email_extractor import EmailExtractor
from supplier_delay_agent.integrations.mock_erp import MockERPService
from supplier_delay_agent.integrations.mock_inventory import MockInventoryService

from .metrics import RISK_METRICS


DATASET = Path(__file__).with_name("risk_assessment_cases.jsonl")
cases = [
    json.loads(line)
    for line in DATASET.read_text(encoding="utf-8").splitlines()
    if line.strip()
]
dataset = EvaluationDataset(
    goldens=[
        Golden(
            name=case["name"],
            input=case["email"],
            expected_output=json.dumps(case["expected"]),
            additional_metadata=case,
        )
        for case in cases
    ]
)


@pytest.mark.parametrize("golden", dataset.goldens, ids=lambda golden: golden.name)
def test_risk_assessment(golden: Golden, tmp_path: Path) -> None:
    case = golden.additional_metadata
    erp_path = tmp_path / "erp.json"
    inventory_path = tmp_path / "inventory.json"
    erp_path.write_text(
        json.dumps(
            [{
                "purchase_order_id": "PO-1001",
                "original_delivery_date": "2026-12-10",
                "materials": [
                    {"material_id": material["material_id"], "quantity": {"value": "1", "unit": "kg"}}
                    for material in case["materials"]
                ],
            }]
        ),
        encoding="utf-8",
    )
    inventory_path.write_text(
        json.dumps(
            [
                {
                    "material_id": material["material_id"],
                    "available": {"value": material["inventory"], "unit": "kg"},
                    "daily_consumption": {"value": material["consumption"], "unit": "kg"},
                }
                for material in case["materials"]
                if material["inventory"] is not None
            ]
        ),
        encoding="utf-8",
    )
    context = AssessmentContext(
        extractor=EmailExtractor(create_chat_model(LLMSettings.from_environment())),
        erp=MockERPService(erp_path),
        inventory=MockInventoryService(inventory_path),
    )
    result = build_assessment_graph().invoke(
        {"email_text": golden.input, "assessment_date": date.fromisoformat(case["assessment_date"])},
        config={"callbacks": [CallbackHandler()]},
        context=context,
    )["assessment"]

    assert_test(golden=golden, metrics=RISK_METRICS)

    expected = case["expected"]
    assert result.overall_classification.value == expected["overall"]
    actual_materials = {material.material_id: material for material in result.material_assessments}
    assert actual_materials.keys() == expected["materials"].keys()
    for material_id, expected_material in expected["materials"].items():
        actual = actual_materials[material_id]
        impact = actual.inventory_impact
        assert actual.risk_classification.value == expected_material["classification"]
        expected_date = expected_material["exhaustion_date"]
        assert impact.inventory_exhaustion_date == (
            date.fromisoformat(expected_date) if expected_date is not None else None
        )
        expected_shortage = expected_material["shortage"]
        if expected_shortage is None:
            assert impact.projected_shortage_quantity is None
        else:
            assert impact.projected_shortage_quantity.value == Decimal(expected_shortage)
        if "no_stockout_projected" in expected_material:
            assert impact.calculation_details.no_stockout_projected is expected_material["no_stockout_projected"]
        if expected_material["classification"] == "insufficient information":
            assert actual.missing_information
