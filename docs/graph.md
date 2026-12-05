# Supplier delay assessment graph

```mermaid
flowchart TD
    START([START]) --> prepare[Validate request and set assessment date]
    prepare --> extract[Extract structured email facts]
    extract --> validate[Validate extraction and source evidence]
    validate --> has_po{Unambiguous PO ID?}
    has_po -- No --> assess[Calculate material impacts and assemble assessment]
    has_po -- Yes --> get_po[Retrieve purchase order]
    get_po --> po_found{PO record found?}
    po_found -- No --> assess
    po_found -- Yes --> get_inventory[Retrieve inventory and daily consumption per material]
    get_inventory --> assess
    assess --> END([END])
```

Missing or ambiguous extracted fields, unavailable PO/material records, and invalid calculation prerequisites are retained as explicit missing information and produce insufficient-information classifications as appropriate. Unexpected model or integration failures are surfaced as technical errors rather than replaced with a success-shaped assessment.

Run the terminal entry point with:

```sh
python -m supplier_delay_agent --email-file supplier-email.txt
```

Pass `--assessment-date YYYY-MM-DD` to provide a reproducible assessment date. Configure the model using `LLM_PROVIDER`, `LLM_MODEL`, and `OPENAI_API_KEY`.
