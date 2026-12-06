# Sample data (synthetic)

All files here are invented. No real client, patient, provider, or insurer data is used.
Never commit real client data to this repository.

| Bundle | Purpose | Expected result |
|---|---|---|
| consistent_bundle | 3 consistent documents | No blocking flags; matter goes straight to READY_FOR_REVIEW; DUPLICATE info flags |
| conflict_bundle | Incident date (03-12 vs 03-14) and injury (mild vs severe) disagree | 2 CONFLICT flags; matter is FLAGGED_REVIEW |
| missing_info_bundle | No location and no provider | 2 MISSING flags; matter is FLAGGED_REVIEW |

Format: plain text with `--- PAGE n ---` marker lines. Line numbers restart at 1 on each page.
PDFs are also accepted by the app; their pages are converted to the same format.
