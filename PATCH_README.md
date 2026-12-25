# LEXVERA 0.2.0 — corpus and retrieval patch

This patch replaces only source/configuration files. It does not include your database, login credentials, model secrets, or PDFs.

## Apply on Windows
1. Stop the running server using Ctrl+C. Extract this ZIP directly into your existing Documents\LEXVERA folder; allow replacement. Do not create an extra nested LEXVERA folder.
2. Make sure all four exact PDFs previously supplied are in `data\corpus\`: IT_Act_2000.pdf, DPDP_Act_2023.pdf, DPDP_Rules_2025.pdf, IT_Intermediary_Rules_2021.pdf.
3. In PowerShell in the LEXVERA folder, run:

```powershell
$backup = ".\runtime\lexvera-before-v020-$(Get-Date -Format yyyyMMdd-HHmmss).sqlite"
Copy-Item .\runtime\lexvera.sqlite $backup -ErrorAction Stop
.\.venv\Scripts\python.exe -m lexvera ingest-official --reindex
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m lexvera evaluate | Tee-Object -FilePath .\docs\LOCAL_LEGAL_EVALUATION.json
.\.venv\Scripts\python.exe -m lexvera serve
```

If reindex reports an error, stop and check it before evaluating. If you used a custom LEXVERA_DATA_DIR, back up that database instead. No package changes are required for the pinned requirements. Login with your existing account and open http://127.0.0.1:8765. Old saved answer snapshots are unchanged: rerun old questions to refresh their evidence.

## Changes and verification
- Four SHA-256-specific layout profiles derived from the supplied PDFs, with validated provision boundaries, page numbers and literal extracted text. Wrong document or layout fails closed instead of silently accepting a partial corpus.
- Same-file reindex preserves existing provision IDs and pins; inserts missing provisions. Tested upgrading the 0.1.0 database with a synthetic test account and a saved pin.
- General retrieval score now weighs heading coverage and normalizes recognition forms. No per-question rules or evaluation labels are used at runtime.
- 125 IT Act sections, 44 DPDP Act sections, 23 DPDP Rules and 23 Intermediary Rules (215 numbered entries, including omitted/historical entries present in these editions). Schedules are not indexed separately.
- Existing 40-question benchmark: 40/40, 0 skipped, citation precision and recall 100%, all 4 expected refusals correct. 12 unit tests passed.
- These are development-environment results using the four exact PDFs, on the SAME benchmark used for debugging. Not independent test accuracy or proof of legal correctness. New holdout questions, effective-date validation, original schedule handling and user-machine verification remain.
- The patch does not verify currency or applicability of legislation or automatically interpret commencement dates. The uploaded editions are the only sources used; omitted or historical entries are not necessarily operative law. The tool remains a research aid, not legal advice.
