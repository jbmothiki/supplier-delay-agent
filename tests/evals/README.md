# DeepEval extraction smoke suite

Install the optional evaluation dependencies:

```sh
.venv/bin/python -m pip install -e '.[dev,eval]'
```

Set `OPENAI_API_KEY` in the environment. The app and the DeepEval judge use
OpenAI; the judge uses `gpt-4o-mini`. Run the evaluation from the repository root:

```sh
DEEPEVAL_TELEMETRY_OPT_OUT=YES RUN_DEEPEVAL=1 .venv/bin/deepeval test run tests/evals/test_supplier_delay.py --identifier extraction-round-1
```

The suite reuses `tests/evaluation/email_extraction_cases.jsonl` and evaluates
each email through the real LangGraph graph with DeepEval's LangChain callback.
It checks the existing expected fields directly in addition to the DeepEval
correctness metric. The four cases are an extraction smoke test, not a
comprehensive risk-assessment dataset.

The normal pytest run skips this suite and does not invoke a live model.
The evaluation sends the synthetic email cases and outputs to OpenAI. Leave
Confident AI unauthenticated if results and traces must remain local.

The end-to-end risk suite reuses synthetic scenarios from existing graph and
business-rule tests, with fixed per-case ERP and inventory fixtures and expected
results in `risk_assessment_cases.jsonl`:

```sh
DEEPEVAL_TELEMETRY_OPT_OUT=YES RUN_DEEPEVAL=1 .venv/bin/deepeval test run tests/evals/test_risk_assessment.py --identifier risk-round-1
```

It checks each expected classification, stockout date, shortage quantity, and
relevant missing evidence deterministically as well as with the DeepEval judge.
