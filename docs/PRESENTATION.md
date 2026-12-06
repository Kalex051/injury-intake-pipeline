# Final Presentation Outline

1. **Problem.** Manual intake reconciliation, up to 45 min per matter; missed conflicts and weak traceability.
2. **Stakeholder value.** Paralegals: faster, cited review. Attorneys: only approved reports. Administrators: audit trail.
3. **Solution.** Document Intelligence pattern with two human gates (diagram from README).
4. **Implementation.** Python service layer, SQLite, Streamlit. Walk the state machine.
5. **AI assistance.** AI drafted code, tests, and docs; the product's AI role is limited to candidate extraction and flags (rule-based in this prototype), with a guard against legal advice. Say honestly what you reviewed and changed.
6. **Validation.** 36 tests mapped to FR/NFR (VALIDATION.md). Show the 403 gate and audit log.
7. **Limitations.** Rule-based extraction, simulated auth, no encryption, keyword guard, no OCR.
8. **Next steps.** LLM extractor behind the same contract with enterprise-authorized API, FastAPI + real auth, PostgreSQL/S3, OCR, UI tests.

Portfolio evidence checklist: repo link, README, 3 screenshots (workbench, 403, report), test output, this outline, design report update.
