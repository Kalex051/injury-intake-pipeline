# Solution Design Report Update: Planned vs Implemented

Author: Krisia Alexander. Builds on Assignment 1 (Follow-Up Coordinator) and Assignment 2
(Matter-Intake Pipeline). The selected capability is the Assignment 2 matter-intake pipeline.

## 1. Selected capability and bounded scope

**In scope:** register a 2 to 4 file bundle, extract cited candidate facts, flag conflict,
missing, and duplicate information, staff review and sign-off, attorney-gated report, audit log.
**Out of scope:** LLM extraction, OCR, real authentication, encryption, REST gateway, email intake,
the Assignment 1 Kanban follow-up board.

## 2. Planned vs implemented

| Area | Planned | Implemented |
|---|---|---|
| Extraction | LLM with confidence | Rule-based, confidence 0.95 labelled / 0.6 narrative / 0.5 unparsed date |
| Interfaces | REST + Workbench + Portal | Service layer + Streamlit Workbench and Portal |
| Storage | S3 + PostgreSQL | SQLite (documents stored as text with SHA-256) |
| Security | OAuth2/JWT, RBAC, AES-256, TLS 1.3 | Role check in service layer only |
| Audit | Immutable log | Append-only table enforced by triggers |
| State machine | 6 states | 7 states (added ATTORNEY_DECIDED), plus a no-flag shortcut |
| Flags | Duplicate, missing, conflict | Same, with BLOCKING / INFO severity |

Every difference is explained in `DESIGN_CHANGES.md`.

## 3. Traceability

| Problem | Requirement | Architecture | Implementation | Evidence | Observed behavior |
|---|---|---|---|---|---|
| Slow manual reconciliation | FR-01, FR-02 | Ingestion + Extraction | `workflow.ingest_bundle`, `extraction.py` | VALIDATION.md FR-01/02 | Bundle ingested in milliseconds with cited facts |
| Conflicting values across documents | FR-03 | Flagging Engine | `flagging.py` | test_flagging, conflict_bundle | 2 conflict flags, matter held in FLAGGED_REVIEW |
| Missing information | FR-03 | Flagging Engine | `flagging.py`, `add_missing_fact` | missing_info_bundle | 2 missing flags until staff add sourced values |
| Weak traceability | FR-02, NFR-02, NFR-04 | Persistence + audit | `get_source_excerpt`, `audit_log` | traceability and audit tests | Click-to-source and a full audit trail |
| Risk of unreviewed data reaching attorney | FR-04, FR-06 | Orchestrator gate | `sign_off`, `get_attorney_report` | gate tests | 403 until sign-off |
| AI overreach | NFR-06 | Guard | `guards.py` | guard test | Generated text blocked on legal-advice language |

## 4. AI assistance

Generative AI assisted with drafting code, tests, and documentation. The author reviews
and runs everything. AI does not make legal decisions, and the product itself gives no legal advice.
(Edit this section to describe exactly how you used AI, in your own words.)
