# Validation Evidence

Run: `python -m unittest discover -s tests -v`
Result when this document was written: **36 tests, all passing** (PDF test needs `reportlab`).

## Requirement traceability

| Req | What was tested | Test (file::name) | Result |
|---|---|---|---|
| FR-01 Register bundle, Matter ID, Document IDs | 3-file bundle gets one matter and 3 documents | test_workflow::test_consistent_bundle_registers_three_docs_and_is_fast | Pass |
| FR-02 Facts have page/line citations | Every extracted fact in every sample resolves to its exact source line (including PDF page 2) | test_extraction::test_every_fact_traces_to_its_source_line, test_pdf | Pass |
| FR-03 Flag duplicate, missing, conflicting | Conflict, missing, duplicate (info), multi-provider not a conflict, rejected ignored | test_flagging::*, test_workflow::DiscrepancyTests | Pass |
| FR-04 Staff edit, reject, approve | Edit sets STAFF_MODIFIED, invalid date refused, note required, reject re-creates missing flag | test_workflow::DiscrepancyTests | Pass |
| FR-05 Structured report | Report has facts with sources, open questions, review status | test_workflow::test_full_flow_to_attorney_decision | Pass |
| FR-06 Block attorney until sign-off | Unapproved matter raises 403 Access Denied | test_workflow::test_attorney_blocked_until_sign_off | Pass |
| NFR-01 30 s | Ingest of 3 documents finishes well under 30 s | test_consistent_bundle_registers_three_docs_and_is_fast | Pass (milliseconds) |
| NFR-02 100% traceability | See FR-02 | | Pass |
| NFR-03 Privacy | No network calls in the code. Encryption not implemented. | Code review | Partial (see limits) |
| NFR-04 Immutable audit | UPDATE/DELETE on audit_log abort; prior value, new value, user, timestamp recorded; denied attempts logged | test_audit_log_is_append_only, test_edit_and_approve..., test_denied_attempts_are_audited | Pass |
| NFR-05 Flesch >= 50 | Report narrative scored by a Flesch function (about 77) | test_report_readability_and_no_legal_advice | Pass (narrative only) |
| NFR-06 No legal advice | Guard blocks liability, "you should sue", "strong case", settlement value | test_guard_blocks_legal_advice | Pass (pattern based) |
| NFR-07 Change control | Code in Git. No prompts or models yet. | Repo | Partial |

## Exceptions and failure cases tested

- 1 file or 5 files: rejected with a clear message.
- Unsupported file type, empty file, corrupt PDF: rejected, and no matter is created.
- Documents with no recognisable facts: matter is created with MISSING flags, no crash.
- Attorney using the staff workbench, staff using attorney actions: 403.
- Sign-off with open flags or unreviewed facts: blocked.
- Second attorney decision on the same matter: blocked.

## Remaining limitations

See README "Known limitations". The main ones: rule-based extraction, simulated login,
no encryption at rest or in transit, keyword-based guard, UI not covered by automated tests.
