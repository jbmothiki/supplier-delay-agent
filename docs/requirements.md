# Supplier delivery delay assessment: requirements

## Objective

Assess a supplier's reported delivery delay against purchase order and inventory data, and provide a structured, evidence-backed indication of potential production risk. This is a proof of concept, not an automated procurement system.

## Scope and constraints

- Accept the text of one supplier email concerning one purchase order per assessment.
- Use an LLM to extract the purchase order ID, revised delivery date, and delay reason. Do not use the LLM to apply business rules or perform calculations.
- Retrieve purchase order information from a mock ERP and inventory levels and daily consumption from a mock inventory system.
- Assess every material on the purchase order and provide both material-level results and an overall classification.
- Use Python, the LangGraph Graph API, Pydantic for structured validation, a configurable LLM provider, and pytest.
- Separate orchestration, integrations, and business logic. Use mock data for external business systems.
- No FastAPI, user interface, database, real ERP or email integrations, human approval workflow, autonomous purchase order modifications, or deployment infrastructure.

## Functional requirements

1. Accept supplier email text and an optional assessment date. If the date is omitted, use the current local calendar date.
2. Extract exactly one unambiguous purchase order ID, a usable revised delivery date, and a delay reason. The extraction must distinguish missing or ambiguous information from confirmed values; it must not invent values.
3. Retrieve the matching purchase order, including its original delivery date and material lines. Retrieve the available inventory and daily material consumption for each relevant material.
4. Validate inputs and retrieved data before calculating. Dates must be usable calendar dates; inventory and consumption must be finite, non-negative quantities in compatible units. Missing, ambiguous, invalid, or unavailable required information must not be treated as zero or as a successful assessment.
5. For each material with positive daily consumption, calculate inventory coverage as available inventory divided by daily consumption. Calculate the stockout date as the assessment date plus the coverage in calendar days rounded down to a whole number. For zero consumption, report that no stockout is projected under the constant-consumption model.
6. Classify each material and the overall purchase order using the rules below. Include supporting evidence and explicitly identify missing or invalid information.
7. Return a structured assessment. It must include the extracted fields, assessment date, original delivery date, material-level inventory and consumption, calculated coverage and stockout date or an explicit no-stockout indication, material-level classifications, overall classification, and reasons or missing evidence. Fields that cannot be established must remain explicitly unavailable rather than fabricated.

## Classification rules

The required information includes an unambiguous purchase order ID, revised delivery date and delay reason, a matching purchase order with an original delivery date and identifiable material lines, and valid inventory and consumption data for each assessed material. If shared order-level information is missing, the overall result is **insufficient information**; if a material's own required data is missing, its result is **insufficient information**.

For a material with all required information:

- If the revised delivery date is on or before the original delivery date, classify it as **non-critical** and explain that no delivery delay was identified.
- Otherwise, if its projected stockout date is on or before the revised delivery date, classify it as **critical**.
- Otherwise, including when zero consumption implies no projected stockout, classify it as **non-critical**.

When material results differ, the overall classification is **critical** if any material is critical; otherwise it is **insufficient information** if any material has insufficient information; otherwise it is **non-critical**. Preserve each material's result and missing evidence even when another material determines the overall classification.

The calculation assumes constant daily consumption and the reported available inventory as of the assessment date. It does not model other replenishments, demand changes, or production scheduling; the output is a potential risk assessment, not a production stoppage forecast.

For deterministic date and shortage calculations, treat reported inventory as available at the start of the assessment date, consume the constant daily amount at the end of each calendar day starting on that date, and treat revised delivery as available only at the end of its stated date. Include both the assessment date and revised delivery date in projected demand. The projected shortage is the positive difference between demand over that inclusive horizon and available inventory, or zero when inventory covers demand. A revised date before the assessment date is insufficient information for a forward projection.

## Acceptance criteria

- A valid delayed email is extracted, matched to a mock order, and assessed using mock inventory data without modifying the order.
- A stockout before or on the revised delivery date is critical; one after it is non-critical. The supporting dates and calculation are present in the result.
- Fractional coverage is rounded down when determining the stockout date; zero inventory produces the assessment date as stockout, and zero consumption produces no projected stockout.
- A revised date on or before the original date is non-critical when required information is available and the assessment explains that no delay was identified.
- Missing, ambiguous, invalid, or unavailable required data produces insufficient information at the appropriate level, with the missing evidence identified. No fabricated value is used.
- Multiple materials are individually assessed, and the overall result follows the stated precedence, including critical plus insufficient-information results.
- An explicitly supplied assessment date is used consistently; when omitted, the current local date is used.
- The LLM provider is configurable, and tests can exercise extraction boundaries without requiring a live LLM or real external systems.
- pytest covers the classification boundaries, calculation and missing-data cases, and the graph's end-to-end flow with controlled test doubles.
