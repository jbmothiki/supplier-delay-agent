"""Opt-in live evaluation: RUN_LLM_EVAL=1 pytest tests/evaluation -q."""

import json
import os
from pathlib import Path

import pytest

from supplier_delay_agent.config import LLMSettings, create_chat_model
from supplier_delay_agent.integrations.email_extractor import EmailExtractor


EVALUATION_DATASET = Path(__file__).with_name("email_extraction_cases.jsonl")


@pytest.mark.skipif(
    os.environ.get("RUN_LLM_EVAL") != "1",
    reason="set RUN_LLM_EVAL=1 to run live model evaluations",
)
def test_actual_model_against_evaluation_dataset() -> None:
    extractor = EmailExtractor(create_chat_model(LLMSettings.from_environment()))
    cases = [
        json.loads(line)
        for line in EVALUATION_DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    for case in cases:
        result = extractor.extract(case["email"])
        expected = case["expected"]
        for field_name in (
            "purchase_order_id",
            "revised_delivery_date",
            "delay_reason",
        ):
            actual_fact = getattr(result, field_name)
            expected_fact = expected[field_name]
            assert actual_fact.status.value == expected_fact["status"]
            if "value" in expected_fact:
                assert str(actual_fact.value) == expected_fact["value"]
            if "evidence_contains" in expected_fact:
                evidence = " ".join(actual_fact.supporting_text).casefold()
                assert expected_fact["evidence_contains"].casefold() in evidence
