"""Terminal entry point for running a supplier delay assessment."""

import argparse
from datetime import date
from pathlib import Path

from supplier_delay_agent.config import LLMSettings, create_chat_model
from supplier_delay_agent.graph import AssessmentContext, build_assessment_graph
from supplier_delay_agent.integrations.email_extractor import EmailExtractor
from supplier_delay_agent.integrations.mock_erp import MockERPService
from supplier_delay_agent.integrations.mock_inventory import MockInventoryService


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Assess supplier delivery delay risk from an email file."
    )
    parser.add_argument(
        "--email-file",
        required=True,
        type=Path,
        help="Path to a text file containing the supplier email",
    )
    parser.add_argument(
        "--assessment-date",
        type=date.fromisoformat,
        help="Assessment date in YYYY-MM-DD format (defaults to local today)",
    )
    args = parser.parse_args(argv)

    model = create_chat_model(LLMSettings.from_environment())
    context = AssessmentContext(
        extractor=EmailExtractor(model),
        erp=MockERPService(),
        inventory=MockInventoryService(),
    )
    result = build_assessment_graph().invoke(
        {
            "email_text": args.email_file.read_text(encoding="utf-8"),
            "assessment_date": args.assessment_date,
        },
        context=context,
    )
    print(result["assessment"].model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
