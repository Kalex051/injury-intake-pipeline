# Design Changes (Planned Design -> Implemented Prototype)

Each row records what changed, why (implementation evidence), and the effect.

| # | Planned (Assignment 2) | Implemented | Rationale | Effect |
|---|---|---|---|---|
| 1 | REST API (`POST /ingest`, `GET /review`, `PUT /facts/{id}`) behind an API gateway | Python service layer (`IntakeService`) with the same payload shapes; Streamlit calls it directly | A bounded prototype needed one runnable app. A gateway adds auth and deployment work with no change to the review logic. | The REST contracts are still the target. `get_review` returns the planned JSON shape. Moving to FastAPI later is a thin wrapper. |
| 2 | Asynchronous ingest (HTTP 202) | Synchronous ingest | Rule-based extraction runs in milliseconds. | Simpler flow. NFR-01 (30 s) is met with a large margin. An LLM extractor would need async again. |
| 3 | LLM extraction engine | Deterministic rule-based extractor with the same output contract | No API keys, no PII leaving the machine (NFR-03 privacy), reproducible tests (matches Temperature 0.0 intent). | Lower recall on free text. Tests are exact. The LLM can replace `extract_facts` without changing callers. |
| 4 | S3 + PostgreSQL | SQLite file | Zero-setup local run. | Same tables and append-only audit. Not production scale. |
| 5 | State machine had no path when extraction finds no blocking flags | `CANDIDATE_PARSED -> READY_FOR_REVIEW` allowed | The consistent bundle produced no flags, so the planned machine had no valid next state. | Clean bundles skip `FLAGGED_REVIEW` but still need staff review of every fact. |
| 6 | Single flag type behavior | Flags have severity: `BLOCKING` (conflict, missing) and `INFO` (duplicate) | Duplicates are normal (the same name appears in every document). Blocking on them would force pointless clicks. | Duplicates show in "Open questions" but never block sign-off. |
| 7 | Fact states: Candidate, Staff Modified, Approved | Added `REJECTED` | Resolving a conflict must set the losing value aside without deleting it. | Rejected facts stay in the report under "Facts set aside" for traceability. |
| 8 | Missing fields only flagged | Staff can add a missing fact with a required source note (`STAFF_ENTERED`) | A missing flag needs a way to be cleared. | Entered facts are marked as staff-entered and have no document citation. |
| 9 | Matter ends at `ATTORNEY_REVIEW` | Added `ATTORNEY_DECIDED` | The attorney's Accept/Reject/Refer decision needs a stored outcome. | Decision, user, and note are saved and audited. |
| 10 | Provider and visit dates treated like other facts | `Provider` and `Date_of_Service` are multi-valued | Two providers or two visits are not a conflict. First test run would have flagged false conflicts. | Fewer false positives. |
| 11 | Conflict resolution implied | Approving one value in a conflict automatically rejects the others and requires a resolution note | Keeps the record consistent and explains the choice. | Every resolution has who, when, why in the audit log. |
