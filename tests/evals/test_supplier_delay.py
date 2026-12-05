"""Opt-in DeepEval smoke tests using the existing extraction dataset."""

import json
import os
from datetime import date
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

from .metrics import EXTRACTION_METRICS


DATASET = Path(__file__).resolve().parents[1] / "evaluation" / "email_extraction_cases.jsonl"
cases = [
    json.loads(line)
    for line in DATASET.read_text(encoding="utf-8").splitlines()
    if line.strip()
]
dataset = EvaluationDataset(
    goldens=[
        Golden(
            input=case["email"],
            expected_output=json.dumps(case["expected"]),
            additional_metadata={"expected": case["expected"]},
        )
        for case in cases
    ]
)


@pytest.mark.parametrize("golden", dataset.goldens, ids=lambda golden: golden.input[:60])
def test_supplier_delay_extraction(golden: Golden) -> None:
    context = AssessmentContext(
        extractor=EmailExtractor(create_chat_model(LLMSettings.from_environment())),
        erp=MockERPService(),
        inventory=MockInventoryService(),
    )
    result = build_assessment_graph().invoke(
        {"email_text": golden.input, "assessment_date": date(2026, 12, 1)},
        config={"callbacks": [CallbackHandler()]},
        context=context,
    )["assessment"]

    assert_test(golden=golden, metrics=EXTRACTION_METRICS)

    for field_name, expected in golden.additional_metadata["expected"].items():
        fact = getattr(result.extraction, field_name)
        assert fact.status.value == expected["status"], field_name
        if "value" in expected:
            assert str(fact.value) == expected["value"], field_name
        if "evidence_contains" in expected:
            evidence = " ".join(fact.supporting_text).casefold()
            assert expected["evidence_contains"].casefold() in evidence, field_name
