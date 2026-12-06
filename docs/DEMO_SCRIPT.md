# Demonstration Script (about 5 minutes)

Setup once: follow README "Setup", then run `streamlit run app.py`.

1. **Problem (30 s).** Staff reconcile multi-document matters by hand, about 45 minutes each.
2. **Clean bundle (60 s).** Sign in as Paralegal. Ingest `consistent_bundle`. Show the facts table,
   pick a fact in "Show source for fact" to show the exact cited line. Status is READY_FOR_REVIEW.
   Click "Approve all unflagged facts", then "Sign off and send to attorney".
3. **Attorney (45 s).** Switch to Attorney. Open the matter, read the report, record ACCEPT.
4. **Conflict bundle (90 s).** As Paralegal, ingest `conflict_bundle`. Show the two red conflict flags.
   Switch to Attorney and open this matter: you get "403 Access Denied". Back as Paralegal, resolve
   each conflict with a note, approve the rest, sign off.
5. **Missing info (45 s).** Ingest `missing_info_bundle`. Add location and provider with source notes.
6. **Audit (30 s).** Open the Audit log expander: who, when, prior value, new value.
7. **Close (30 s).** Limits and next steps (see PRESENTATION.md).

No browser available? Run `python demo.py` for the same story in the terminal.
