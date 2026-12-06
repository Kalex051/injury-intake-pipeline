# Final Project Questions and Answers

## What problem does this solve?
Intake staff at a personal-injury office reconcile 2 to 4 documents per matter by hand, up to about
45 minutes each. Facts get missed, duplicated, or conflict (for example two different incident dates),
and it is hard to trace a fact back to its source.

## Who benefits, and how?
- **Paralegals:** cited candidate facts and automatic flags replace manual searching.
- **Attorneys:** see only reports that a paralegal reviewed and signed off.
- **Office administrators:** an audit trail shows who changed what and when.

## What was implemented?
A bounded end-to-end prototype: ingest a bundle, extract cited facts, flag conflict, missing, and
duplicate items, staff review and sign-off, an attorney gate (403 until sign-off), a Markdown report,
an attorney decision, and an append-only audit log. Interfaces: a Streamlit workbench and portal plus a
CLI demo. Data: synthetic sample bundles.

## What is the architecture?
Document Intelligence pattern with layered services (see ARCHITECTURE.md): ingestion, extraction,
flagging, workflow orchestrator, persistence, guard, and two UIs. Two human gates control release.

## Where does AI assist, and where does it stop?
AI assistance in the product is limited to candidate extraction and flagging (rule-based in this
prototype, designed so an LLM can replace it). It never approves facts, sends messages, or gives legal advice;
a guard blocks legal-advice wording. AI also helped draft the project code, tests, and docs; the author
runs, reviews, and is responsible for them. (Describe your own use in your own words in the report.)

## How was it validated?
36 automated tests mapped to FR-01 to FR-06 and NFR-01, 02, 04, 05, 06, covering normal inputs,
conflicts, missing data, bad files, role violations, and audit immutability. See VALIDATION.md.

## What changed from the plan, and why?
Eleven recorded changes (DESIGN_CHANGES.md), for example the added REJECTED state, flag severities,
and a state-machine path for bundles with no flags.

## What are the limitations?
Rule-based extraction, no OCR, simulated login, no encryption, keyword-based guard, SQLite, UI checked by hand.

## What are the next steps?
LLM extractor behind the same contract using only enterprise-authorized APIs, FastAPI with real
authentication, PostgreSQL and object storage with encryption, OCR, UI tests.

## How do I run and demonstrate it?
README "Setup", "Run", and "Test"; demonstration path in DEMO_SCRIPT.md; `python demo.py` for a terminal demo.
