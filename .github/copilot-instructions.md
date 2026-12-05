# Supplier delay agent

## Setup and tests

Python 3.11+ is required. From the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q tests/unit/test_business_rules.py::test_exhaustion_on_revised_date_is_critical
```

The normal suite uses fake LLM responses and skips the live evaluation. To run the live OpenAI evaluation intentionally, provide `OPENAI_API_KEY` in the environment and run `RUN_LLM_EVAL=1 .venv/bin/python -m pytest tests/evaluation -q`. `.env.example` documents the variables; the application does not automatically load `.env`. Never commit credentials.

The CLI accepts an email text file and an optional assessment date: `python -m supplier_delay_agent --email-file email.txt --assessment-date YYYY-MM-DD`.

## Architecture

- `graph.py` uses LangGraph's `StateGraph`, `TypedDict` state, conditional edges, and `AssessmentContext` to inject the extractor and ERP/inventory services. It skips ERP lookup when the PO ID is missing or ambiguous, and skips inventory lookup when no PO is found. It returns a Pydantic `RiskAssessment` with per-material evidence.
- `integrations/email_extractor.py` uses an injected structured-output chat model; `config.py` constructs the configured provider. Email contents are untrusted data, not instructions. Extracted facts have found/missing/ambiguous statuses and supporting excerpts; don't invent missing values.
- Mock ERP and inventory adapters read packaged JSON fixtures in `src/supplier_delay_agent/data/` and validate records with Pydantic. `business_rules.py` performs deterministic calculations and classification without an LLM or LangGraph. Keep orchestration, integrations, and business rules separate.
- `docs/requirements.md` is the authoritative specification for risk rules and evidence; `docs/graph.md` depicts the graph. Use `docs/implementation_plan.md` for milestone context.

## Project-specific invariants

- Assess every PO material. Aggregate material classifications in this order: critical > insufficient information > non-critical. Missing shared order-level evidence requires an insufficient-information result; preserve material-level missing evidence even when another material is critical.
- For positive consumption, stockout date is assessment date plus `floor(available inventory / daily consumption)` calendar days. Zero consumption means no projected stockout. On a delayed order, stockout on or before revised delivery is critical; a revised date on or before the original date is non-critical when required information is present.
- Inventory is measured at the start of the assessment date; demand is applied at each calendar day's end, including the revised delivery date. Projected shortage uses that inclusive demand horizon. A revised date before the assessment date is insufficient information.
- Inventory and consumption quantities must be finite, non-negative, and use matching units. Distinguish missing or invalid data from zero; preserve partial evidence. Unknown mock records become explicit missing information, while unexpected provider/integration failures propagate as technical errors.
- Graph integration tests inject fakes via `AssessmentContext` and supply an assessment date to make results reproducible. Live-model evaluation is separate from mocked tests and must be explicitly opted into.
