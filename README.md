# Supplier delay agent

A Python proof of concept that extracts delivery updates from supplier emails
and assesses potential inventory impact using mock ERP and inventory data.
LangGraph orchestrates the workflow; inventory calculations and risk
classification are deterministic.

**Proof of concept only:** results require human review. Extraction is
probabilistic and supporting excerpts are not a guarantee that every extracted
date is correct. The model receives the email text: use synthetic data unless
you have authorization to share it with your configured provider.

## Setup

Requires Python 3.11 or newer. From the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
```

Set `OPENAI_API_KEY` in your environment without committing it. Optional
`LLM_PROVIDER` and `LLM_MODEL` settings are shown in `.env.example`; OpenAI
is the currently supported provider. The application does not load `.env`
automatically. Model calls may incur provider charges.

## Run an assessment

Run the included synthetic email example:

```sh
.venv/bin/python -m supplier_delay_agent --email-file examples/supplier_email.txt --assessment-date 2026-12-01
```

Replace the example path with a UTF-8 supplier email file. The assessment date
is optional and defaults to the current local date. The command prints a
structured JSON assessment. The mock data includes purchase orders `PO-1001`
and `PO-1002`; all records are synthetic. Unknown orders and missing information
are reported explicitly.

## Tests and evaluation

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q tests/unit/test_business_rules.py::test_exhaustion_on_revised_date_is_critical
```

The normal tests use fake LLM responses and skip live evaluations. For the
opt-in OpenAI evaluation, set `OPENAI_API_KEY` and run:

```sh
RUN_LLM_EVAL=1 .venv/bin/python -m pytest tests/evaluation -q
```

See [tests/evals/README.md](tests/evals/README.md) for the optional DeepEval
suites, which invoke both the application model and an OpenAI judge.

## Design and scope

The graph extracts PO ID, revised delivery date, and delay reason, retrieves
local mock records, assesses every material, and returns supporting evidence.
Overall classifications use the precedence **critical > insufficient
information > non-critical**. The calculation uses constant daily consumption
and calendar days, and includes the revised delivery date in projected demand.

See [requirements](docs/requirements.md) for the complete rules and
[graph](docs/graph.md) for the workflow diagram. The POC does not connect to
real ERP or email systems, modify purchase orders, or provide a web interface.

## License

No license has been specified for this project.
