# Injury Intake Pipeline

AI-assisted matter-intake prototype for a personal-injury law office (CEN 4010 final project).
It turns a bundle of 2 to 4 intake documents into source-cited candidate facts, flags
conflicting, missing, and duplicate information, makes a paralegal review and sign off, and
only then releases a structured report to the attorney.

**Repository:** https://github.com/Kalex051/injury-intake-pipeline

## Purpose

Intake staff spend up to about 45 minutes reconciling each multi-document matter by hand.
This prototype shows the "Document Intelligence" pattern with strict human authority:

- The AI side only extracts candidate facts and flags problems.
- A paralegal approves, edits, or rejects every fact (Human Gate 1).
- The attorney only sees reports a paralegal has signed off (Human Gate 2).
- The system never gives legal advice.

## Architecture summary

```
Upload (2-4 files) -> Ingestion -> Extraction (page/line citations) -> Flagging
        -> Staff Review Workbench -> Sign-off -> Attorney Portal -> Decision
                     (every step writes to an append-only audit log)
```

| Planned component | Prototype module |
|---|---|
| Ingestion Service | `intake/workflow.py` (`ingest_bundle`), `intake/loaders.py` |
| AI Extraction Engine | `intake/extraction.py` (rule-based stand-in, same output contract) |
| Discrepancy and Flagging Engine | `intake/flagging.py` |
| Workflow Orchestrator (state machine, gate) | `intake/workflow.py` |
| Persistence (S3 + PostgreSQL) | `intake/db.py` (SQLite) |
| Retained-authority guard | `intake/guards.py` |
| Report composition | `intake/report.py` |
| Staff Workbench + Attorney Portal | `app.py` (Streamlit) |

Matter states: `REGISTERED -> CANDIDATE_PARSED -> FLAGGED_REVIEW <-> READY_FOR_REVIEW ->
APPROVED_REPORT -> ATTORNEY_REVIEW -> ATTORNEY_DECIDED`.

Diagrams: `docs/ARCHITECTURE.md`. More detail: `docs/SOLUTION_DESIGN_REPORT_UPDATE.md`, `docs/DESIGN_CHANGES.md`, `docs/QA.md`, and the full report `docs/CEN4010_Final_Solution_Design_Report.docx`, and the slides `docs/Injury_Intake_Pipeline_Final_Presentation.pptx`. Saved test output: `docs/test_output.txt`.

## Prerequisites

- Python 3.10 or newer
- Git
- Windows PowerShell (commands below), or any terminal

## Setup (PowerShell)

```powershell
git clone https://github.com/Kalex051/injury-intake-pipeline.git
cd injury-intake-pipeline
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

If PowerShell blocks the activate script, run this once, then activate again:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## Run

Command-line demo (no browser needed, nothing is saved):

```powershell
python demo.py
```

Web app:

```powershell
streamlit run app.py
```

Demonstration path (about 5 minutes) is in `docs/DEMO_SCRIPT.md`.

## Test

```powershell
python -m unittest discover -s tests -v
```

The tests use only the Python standard library. The PDF test is skipped unless `reportlab`
is installed (`pip install reportlab`). Results and what each test proves are in
`docs/VALIDATION.md`.

## Sample and authorized data guidance

- `data/samples/` contains only invented, synthetic documents. Use those for demos.
- Never commit real client, patient, or insurer data. Use only data you are authorized to use.
- Do not send real client data to any public AI tool. This prototype makes no network calls.
- The local database `data/intake.db` is git-ignored.

## Known limitations

- Extraction is rule-based (labelled fields plus one narrative-date rule), not an LLM. It misses
  facts that are not written as `Label: value` lines. Scanned PDFs (images) are not OCR'd.
- Conflict detection compares text after light normalization. Two different wordings of the
  same injury are flagged for human review (a false positive by design).
- The legal-advice guard is a keyword/pattern check, not a classifier.
- Login is simulated with a sidebar role picker. No OAuth2/JWT, TLS, or AES-256 at rest.
- SQLite stands in for PostgreSQL and S3. Single-user, not built for concurrent writes.
- No REST API yet. The service layer is API-shaped (see `docs/DESIGN_CHANGES.md`).
- The Streamlit UI has been smoke-checked by hand only. The service layer has automated tests.

## Project layout

```
app.py                Streamlit UI
demo.py               Command-line demonstration
intake/               Service code (loaders, extraction, flagging, workflow, report, guards, db)
tests/                Automated tests
data/samples/         Synthetic sample bundles
docs/                 Design report update, change log, validation, demo script, presentation
```
