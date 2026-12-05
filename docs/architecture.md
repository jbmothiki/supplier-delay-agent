# Supplier delivery delay assessment: architecture

## Overview

A Python application uses the LangGraph Graph API to coordinate extraction, mock data retrieval, deterministic assessment, and structured output. Pydantic models define and validate data at component boundaries. The LLM extracts facts from the email; it does not decide risk or calculate inventory exhaustion. The proof of concept exposes a Python callable and a minimal terminal entry point; it has no web API or user interface.

The graph uses a `StateGraph` with a `TypedDict` state, `START` and `END`, and conditional routing to skip retrieval when the extracted purchase order ID is unusable. The LLM and mock repositories are injected as runtime context dependencies. Pydantic validates application data at component boundaries, including the final result.

## Component responsibilities

| Component | Responsibility |
| --- | --- |
| Input and result models | Validate the email and optional assessment date, represent extracted fields and their uncertainty, and define purchase order, inventory, material assessment, evidence, and final result structures. Preserve unavailable values explicitly. |
| LLM extraction integration | Use a configurable provider and model to extract one purchase order ID, revised delivery date, and delay reason into a validated structured representation. Surface missing or ambiguous values and extraction errors; do not infer unsupported facts. |
| Mock ERP integration | Look up the purchase order by ID and return its original delivery date and material lines, or an explicit not-found/error result. Never modify an order. |
| Mock inventory integration | Return available inventory and daily consumption for each material, including units, or an explicit missing/error result. |
| Business logic | Validate assessment evidence, compute coverage and stockout dates, apply per-material and overall classification rules, and construct explanatory evidence. It is independent of the LLM and graph runtime. |
| LangGraph orchestration | Carry validated state through extraction, retrieval, assessment, and result construction; route around unavailable prerequisites and retain evidence of failures. |
| Tests | Use pytest and controlled LLM and integration doubles to verify calculations, classification, error paths, and graph behavior without network calls. |

## Data flow

1. The caller submits email text and optionally an assessment date. The orchestration establishes the assessment date once, using the current local date only if no date was supplied.
2. The extraction integration sends the email to the configured LLM and validates its structured response. Missing, ambiguous, or invalid extracted fields are recorded, not guessed.
3. If an unambiguous purchase order ID is available, the mock ERP is queried. For each identifiable material on a retrieved order, the mock inventory system is queried.
4. The business logic checks the required evidence, calculates coverage and stockout where possible, and classifies each material. Shared missing order-level evidence makes the overall assessment insufficient; material-specific missing evidence affects that material.
5. The business logic aggregates material results using **critical > insufficient information > non-critical**, and the graph returns a validated structured assessment containing the evidence, assumptions, and any missing information.

The graph should retain useful partial evidence even if a prerequisite is missing. An unparseable LLM response, provider failure, missing mock record, or invalid retrieved value must be surfaced as an explicit assessment limitation rather than silently replaced with a plausible value.

## Rules and evidence

The authoritative rules and acceptance criteria are in [requirements.md](requirements.md#classification-rules). In particular, stockout uses calendar days, with fractional coverage rounded down, and zero consumption is represented as no projected stockout rather than a fabricated date. A stockout on the revised delivery date is critical for a delayed order. For shortage calculations, inventory is available at the start of the assessment date; constant daily consumption is applied at the end of each calendar day, including the assessment date and the revised delivery date. The revised delivery is assumed usable only at the end of that date. A revised date before the assessment date cannot support a forward projection and yields insufficient information. The assessment does not model other receipts or changing consumption.

The result should associate each classification with its inputs and rationale: original and revised dates, inventory, consumption, coverage, projected stockout or no-stockout indication, and missing or invalid evidence. Record the reported delay reason as extracted evidence, not as a factor that overrides the deterministic risk rules.

## Boundaries and configuration

- OpenAI is the initial LLM provider. Provider and model settings are configurable, while the extraction integration remains separate from business logic. Credentials must be supplied through the environment and must not be committed.
- Mock ERP and inventory data are local to the proof of concept; their interfaces keep retrieval separate from orchestration and calculation.
- Mock ERP and inventory records are checked-in JSON fixtures. They are read-only and do not require a database.
- The project uses Python 3.11 or newer. Runtime dependencies are LangGraph, LangChain OpenAI, and Pydantic; pytest is a development dependency.
- The assessment date is a calendar date, not a delivery timestamp. No intraday delivery or consumption ordering is modeled.
- A single email must identify one purchase order. Multiple or ambiguous order IDs are not resolved by guessing.
- No real ERP or email connection, persistence, API, user interface, approval, purchase order modification, or deployment infrastructure is part of this design.

## Verification

Use focused pytest tests for the specified date and stockout boundaries, fractional coverage, zero inventory and consumption, no-delay cases, invalid and missing evidence, multiple-material aggregation, and the graph's complete and incomplete paths. Inject a controlled extraction response and mock integrations so tests are repeatable and do not require a live provider.
