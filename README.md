# LEXVERA
**Local legal research workspace · v0.2.0 submission candidate**

LEXVERA indexes edition-specific Indian technology and data-protection legislation, retrieves passages, verifies citations and preserves research per matter. It is an installable research prototype, not legal advice or a determination of law currently in force.

## Honest release status
Four supplied legal PDFs are bundled. The recorded Windows evaluation in `docs/LOCAL_LEGAL_EVALUATION.json` passed 40/40 (465 ms). A fresh test run in the packaging environment passed 12/12 unit tests, but its pypdf 5.9.0 rejected two verified layout profiles; the partial benchmark ran 24/40. Use the pinned dependencies and verify all four imports before submission. Clean Windows installation, independent manual review and live LLM mode are not certified by this package.

## 1. Install and run (Windows, Python 3.12)
Extract the ZIP into a dedicated folder. Open PowerShell **in the LEXVERA directory** (where setup.ps1 lives). Use Python 3.12, not 3.15. Internet is needed for initial pip installation . No Docker, Node, cloud account or API key is required for extractive mode.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
```

The installer creates an isolated environment, installs dependencies, checks their compatibility, prompts for a local username/password, imports a fictional smoke-test dataset, imports the four bundled government PDFs, and runs the web server at http://127.0.0.1:8765. Sign in with the account you created. If the browser opens before the server starts, refresh once.

The execution-policy flag is scoped to this PowerShell process. It does not change your system-wide policy. Review the script before running it.

To start again later:
```powershell
.\.venv\Scripts\python.exe -m lexvera serve
```
To skip download attempts on a restricted network:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -SkipDownload
```

### Linux/macOS
With Python 3.12 installed: `sh setup.sh`. The server binds to loopback only; open the printed URL. Requirements are pinned to the versions present in the build interpreter; platform-specific wheel availability still needs a fresh installation test.

## 2. Import the official legal corpus
Source manifest: `data/sources.json`. These are edition-specific documents, not guaranteed current consolidated law. Retain originals unmodified.

| Save as | Official source | Starting page |
|---|---|---:|
| IT_Act_2000.pdf | [India Code – IT Act consolidation as on 27 June 2025](https://indiacode.gov.in/server/api/core/bitstreams/770a7d02-48f2-4274-bab9-10d0f48ee264/content) | 7 |
| DPDP_Act_2023.pdf | [India Code – DPDP Act as on 19 November 2025](https://www.indiacode.nic.in/bitstream/123456789/22037/1/a2023-22.pdf) | 4 |
| DPDP_Rules_2025.pdf | [MeitY – Gazette G.S.R. 846(E), 13 November 2025](https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf) | 24 |
| IT_Intermediary_Rules_2021.pdf | [MeitY – IT Rules consolidation updated 10 February 2026](https://www.meity.gov.in/static/uploads/2026/03/0b576f2071694b52e4cd6bb1b6dfab1e.pdf) | 1 |

Check the official [DPDP rules and commencement notifications page](https://www.meity.gov.in/documents/act-and-policies/digital-personal-data-protection-rules-2025-gDOxUjMtQWa) and [IT Rules notifications page](https://www.meity.gov.in/documents/gazettes-notifications/information-technology-intermediary-guidelines-and-digital-media-ethics-code-rules-2021-it-rules-2021-IjM5QjMtQWa) for corrigenda and amendments. DPDP commencement is phased; do not equate text present in a statute with an obligation currently in force. This build does not automatically consolidate subsequent Gazette amendments or determine commencement.

Place downloaded files in `data/corpus` with the exact filenames above. Then stop the server (Ctrl+C), run:

```powershell
.\.venv\Scripts\python.exe -m lexvera ingest-official
.\.venv\Scripts\python.exe -m lexvera serve
```

The importer reports per-document success, section count and checksum, or an explicit failure. Manual PDF/HTML import through Document library accepts a unique version key, title, provision type, edition, first substantive PDF page and optional source URL. The parser supports numbered provisions in selectable-text PDFs and HTML. Scanned PDFs need prior OCR; schedules remain in the original PDF, not independently indexed. The parser is heuristic: **inspect each document's section list and text against the original before relying on it**. An automatic count check prevents obviously incomplete official imports from being accepted.

Original files are retained with SHA-256 provenance. Version identifiers cannot be overwritten with a different checksum, preserving the historical citation record. To import a different edition, assign a new key (the benchmark refers to the four manifest keys).

## 3. Use the application
- **Research:** Create or select a matter; ask a question referencing a document or provision. The response contains exact retrieved excerpts, a source number, edition and original page. Click the citation to read its complete stored section, and open the original PDF at that page. Pin relevant passages.
- **Research note:** Open the matter and choose Print research note; print to PDF using your browser. The entire saved question history and evidence are displayed. Review the result before sharing.
- **Document library:** View sources, select a document, search provision numbers and headings, open original files or upload new documents.
- **Evaluation:** Run the 40-question legal benchmark after loading all four required documents. Use the six-question fictional smoke test only to verify application mechanics. Unavailable expected provisions are marked not run. A partial score is not a final benchmark.
- **Usage & status:** Inspect elapsed research-request time, answer/refusal outcomes and model mode. Usage rows do not store questions or API keys. Matter history does store questions locally.

## 4. Configure retrieval and optional LLM
Default mode is **extractive**: no external model requests, no model-generated legal conclusions. Local BM25-style term relevance combines with TF-IDF/reduced-dimensional LSA dense embeddings, query synonyms, term coverage and title matches. This is a locally fitted embedding model, not a neural pretrained embedding model. Sections are chunked into overlapping windows and deduplicated by provision.

For a local or trusted OpenAI-compatible LLM endpoint, copy `settings.example.json` to `settings.local.json`. Set `provider` to `openai-compatible`, `endpoint` to the full chat completions URL, and `model` to an available model name. The example endpoint is local Ollama; if you already have a model installed, use its exact name. Do not paste keys into files. For an external provider, set the configured environment variable in the terminal before launching:
```powershell
$env:LEXVERA_API_KEY = "<your key>"
```
The LLM selects verbatim excerpts and IDs from the retrieved passages. The application rejects fabricated IDs, altered quotations, invalid JSON and model failures. Empty evidence is a refusal. LLM mode sends questions and retrieved passages to the configured endpoint; use a local endpoint for confidential materials. Model mode is not yet live-tested in this build.

Optional pretrained local embeddings: install sentence-transformers separately into the virtual environment, obtain a trusted supported model folder, and set `embedding_model` to its absolute local path. Code loads only local model files with remote code disabled. If the optional model is unavailable the index reports an error rather than silently pretending to use it. The normal installer does not need PyTorch or a model download. Do not enable optional features until the base install passes.

## 5. Architecture and safeguards
```text
Original PDF/HTML -> parser -> SQLite documents + sections
                               -> overlapping retrieval chunks
Question -> lexical score + dense LSA similarity -> eligible sections
         -> exact extractive evidence OR configured LLM evidence selection
         -> exact quotation/ID check -> cited evidence OR refusal
         -> saved answer, pins, usage latency
```
- Local SQLite foreign keys, salted scrypt credentials, expiring opaque session tokens, per-user matter authorization, input limits, same-origin request validation and conservative browser headers.
- Corpus text is treated as untrusted data in model prompts. The model has no write access, database or external tools.
- Source text shown is extracted/whitespace-normalized and not a legal interpretation. Source originals are available for verification.
- The parser cannot resolve every layout or scan. Retrieval confidence is heuristic; even exact quotations may be irrelevant. This is not a comprehensive legal-advice or production security system. Server binds to 127.0.0.1; a real multi-user law-firm deployment requires administrator-controlled TLS, access controls, backups, security review and a model/privacy decision.

## 6. Tests and evaluation
```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m lexvera evaluate --demo
.\.venv\Scripts\python.exe -m lexvera evaluate
```
Citation precision = correct unique cited provisions / all cited provisions. Recall = matched expected provisions / all expected provisions. Exact-case accuracy = cases with matching citation set and correct answer/refusal status / cases run. Refusal rate = refused cases / cases run. Missing expected provisions are skipped explicitly; no denominator yields null instead of a fabricated percentage.
The legal benchmark is authored provision-level lookup questions across the four target documents, including four refusal cases. It is a draft; check each expected provision against the imported edition, add realistic paraphrases and post-review holdout queries. See the recorded local evaluation and fresh packaging test evidence in docs. Benchmark citation accuracy is not general legal accuracy.

## 7. Troubleshoot and uninstall
- Python missing: install 64-bit Python 3.12 and verify `py -3.12 --version`; don't mix environments.
- Dependency error: preserve the exact pip error; do not downgrade unrelated libraries in your other projects. This environment intentionally has no MCP/Chroma/ONNX requirements.
- Download or parser error: manually download the listed official PDF, verify filename and PDF signature, check the starting page, inspect the count and original. Do not override the minimum expected count to hide a parser failure.
- No supporting evidence: verify the document is loaded and query a specific provision; never invent an answer.
- Port occupied: `python -m lexvera serve --port 8766` using the project's python.
- LLM error: verify provider endpoint/model name and local server status; the application returns a visible refusal when model validation fails.
- Back up `runtime/` before changing documents. Stop server; delete the extracted folder to uninstall (this deletes local accounts, imported copies and matter history). Do not share runtime with the final source zip.

## 8. What remains before final submission
Import and inspect all four official PDFs; apply or document amendment/corrigendum status; test against the 40-case set, manually review at least 20 output answers and record any corrections; test live LLM and optionally neural embeddings; verify real browser UX, print/export and new document upload; run a clean install on Windows and separately verify reproducibility; create the versioned release including unmodified official corpus, actual evaluation results, final README/changelog and record a 5–8 minute demo (portal overview separately says 2–5 minutes; ask recruiter which length takes precedence or target exactly five minutes). Complete the outstanding checks before hand-in.

AI assistance was used to generate the initial source, UI, tests and documentation. The candidate must review, run and understand the code and disclose this assistance in their submission. Do not present these automated results as personal work performed or manually reviewed if that has not happened.
