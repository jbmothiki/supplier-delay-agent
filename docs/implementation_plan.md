# Supplier delivery delay POC: implementation plan

## LangGraph design

Use the official LangGraph Graph API: a `StateGraph` with a `TypedDict` state, nodes that return partial state updates, `START`/`END`, and a conditional edge that skips retrieval when the extracted purchase order ID is unusable. Inject the LLM and mock repositories through `context_schema`, rather than putting dependencies in graph state or using globals.

Use Pydantic for domain input, extraction, integration, and final result validation. LangGraph's Pydantic state validation applies to graph input, not every node update or the returned dictionary, so validate the final result at the application boundary.

Official references:

- [Graph API: state and nodes](https://docs.langchain.com/oss/python/langgraph/graph-api#state)
- [Conditional edges](https://docs.langchain.com/oss/python/langgraph/graph-api#conditional-edges)
- [Runtime context](https://docs.langchain.com/oss/python/langgraph/graph-api#runtime-context)
- [Pydantic state limitations](https://docs.langchain.com/oss/python/langgraph/graph-api-state#use-pydantic-models-for-graph-state)

## Milestones

### 1. Project foundation

**Objective:** Establish a minimal Python package, test runner, and configuration conventions.

**Components and files:**

- Create `pyproject.toml`, `.gitignore`, `.env.example`, `src/supplier_delay_agent/__init__.py`, and `tests/`.
- Update `docs/architecture.md` to record the agreed graph shape, OpenAI as the initial backend, JSON mock fixtures, and Python-callable entry point.

**Dependencies:** None.

**Acceptance criteria:**

- The package installs and pytest discovers tests.
- Runtime and test dependencies are declared without dotenv or web-framework dependencies.
- The example environment file contains variable names/placeholders only, never secrets.

**Test scenarios:**

- Install the project and run pytest with no tests initially.
- Confirm pytest discovers a minimal test module.

### 2. Validated data contracts

**Objective:** Define validated models for inputs, extracted facts, integration records, and assessment results.

**Components and files:**

- Create `src/supplier_delay_agent/models.py`.
- Create `tests/unit/test_models.py`.
- Define Pydantic models for email input/extraction, PO and material lines, inventory records, material-level results, and the final assessment.

**Dependencies:** Milestone 1.

**Acceptance criteria:**

- Missing or ambiguous extraction fields remain unavailable.
- Invalid dates, negative or non-finite quantities, and incompatible units are rejected or represented as explicit missing evidence.
- The final result represents order- and material-level classifications without fabricating fields.

**Test scenarios:**

- Parse valid extraction and integration records.
- Validate missing/ambiguous extracted fields and absent records.
- Reject invalid dates and negative/non-finite quantities.
- Verify incompatible units are represented as missing evidence rather than silently converted.

### 3. Deterministic business rules

**Objective:** Implement inventory coverage, stockout date calculation, and deterministic classification separately from LangGraph and the LLM.

**Components and files:**

- Create `src/supplier_delay_agent/business_rules.py`.
- Create `tests/unit/test_business_rules.py`.

**Dependencies:** Milestone 2.

**Acceptance criteria:**

- Coverage uses available inventory divided by positive daily consumption.
- Stockout date is the assessment date plus coverage rounded down to whole calendar days.
- Zero consumption means no projected stockout; zero inventory means stockout on the assessment date.
- Per-material and overall classification follow the requirements, including critical > insufficient information > non-critical precedence.

**Test scenarios:**

- Fractional coverage and zero inventory/consumption.
- Stockout before, on, and after the revised delivery date.
- Revised date on or before the original delivery date.
- Missing evidence and mixed material outcomes.

### 4. Mock business-system adapters

**Objective:** Provide read-only mock ERP and inventory lookups backed by checked-in JSON fixtures.

**Components and files:**

- Create `src/supplier_delay_agent/integrations/mock_erp.py` and `mock_inventory.py`.
- Create `src/supplier_delay_agent/data/mock_erp.json` and `mock_inventory.json` as package resources.
- Create `tests/unit/test_mock_integrations.py`.

**Dependencies:** Milestone 2.

**Acceptance criteria:**

- Known purchase order/material records return validated models.
- Unknown IDs, missing materials, and unit mismatches are explicit outcomes.
- The adapters provide no mutation path.

**Test scenarios:**

- Successful PO, inventory, and consumption lookups.
- Unknown PO and unknown material.
- Missing inventory/consumption records and incompatible units.

### 5. Configurable extraction integration

**Objective:** Implement the first configurable LLM extraction integration, using OpenAI as the initial provider.

**Components and files:**

- Create `src/supplier_delay_agent/config.py`.
- Create `src/supplier_delay_agent/integrations/email_extractor.py`.
- Create `tests/unit/test_email_extractor.py`.
- Configure provider and model through environment variables; inject a LangChain chat model into the adapter for testing.

**Dependencies:** Milestones 1 and 2.

**Acceptance criteria:**

- Extraction returns validated PO ID, revised date, and delay reason, while preserving missing or ambiguous facts.
- Tests require no live model call.
- Provider/network failures and malformed responses surface as technical errors; semantic missing or ambiguous facts are represented as insufficient information.
- Unsupported provider settings fail explicitly.

**Test scenarios:**

- Extract a valid email using a controlled fake model.
- Missing or ambiguous PO ID, delivery date, or reason.
- Malformed model response.
- Provider failure and unsupported provider configuration.

### 6. LangGraph orchestration

**Objective:** Compile a minimal graph coordinating extraction, retrieval, and assessment.

**Components and files:**

- Create `src/supplier_delay_agent/graph.py`.
- Create `src/supplier_delay_agent/__main__.py` and register the `supplier-delay-agent` terminal command.
- Create `docs/graph.md` with the Mermaid data-flow diagram.
- Create `tests/integration/test_assessment_graph.py`.
- Use `TypedDict` state for assessment data and a small runtime context for the extractor and repositories.
- Define nodes for extraction, conditional retrieval, and assessment; terminate at `END`.

**Dependencies:** Milestones 3, 4, and 5.

**Acceptance criteria:**

- The graph compiles and can be invoked with injected fakes.
- Retrieval is skipped when there is no usable PO ID.
- Partial evidence is retained for assessment.
- Technical errors are surfaced and not converted into success-shaped assessments.
- A terminal command accepts an email file and optional assessment date.

**Test scenarios:**

- Complete assessment.
- Missing/ambiguous PO ID with retrieval skipped.
- PO not found or inventory partially unavailable.
- Multiple materials with mixed outcomes.
- Surfaced technical errors.

### 7. Public callable and end-to-end behavior

**Objective:** Provide the agreed Python-callable entry point and verify the full assessment flow.

**Components and files:**

- Create `src/supplier_delay_agent/service.py` with `assess_supplier_email(email_text, assessment_date=None)`.
- Create `tests/test_assessment_flow.py`.

**Dependencies:** Milestone 6.

**Acceptance criteria:**

- The callable returns a Pydantic-validated structured assessment.
- A supplied assessment date is honored; if omitted, the runtime's local calendar date is used.
- End-to-end tests use fixture data and a fake extractor, make no network calls, and verify supporting evidence and overall precedence.
- No web API, UI, database, or deployment work is introduced; the terminal command is provided in Milestone 6.

**Test scenarios:**

- Successful delayed-order flow through extraction, retrieval, calculation, and classification.
- Insufficient-information flow with explicit missing evidence.
- Assessment date override and omitted-date behavior.
- Critical plus insufficient-information materials yielding a critical overall result.

## Confirmed decisions and assumptions

- OpenAI is the initial provider; configuration and an injectable model boundary keep extraction separate from business rules.
- Provider/network failures are surfaced as technical errors, not business classifications.
- Quantities require matching units; no conversions are added.
- Mock ERP and inventory data are checked-in JSON fixtures.
- A terminal entry point is included with graph orchestration by explicit user direction; the Python-callable API remains for Milestone 7.
- “Current local date” means the runtime's system-local date.

No blocking architectural decisions remain.
