# LawVN Local P0 + B01 — feature preview

Local URL: http://127.0.0.1:8765

This is a single-operator synthetic test workspace in the merged LawVN repo, not the integrated V5.5 production UI. No public listener or approved corpus. R01 stays HOLD. Existing RF-B2/R3 archives have not been recovered here; newly written adapters implement selected ideas rather than claiming exact R2/R3 source reuse.

## Source
- Baseline: ab129503 (existing B02 workflow, A02 runtime, A03 gateway, K02 memory).
- Merged V5.5 backend, GitHub main and ui-upgrade. Chat.tsx and voice/mic.ts conflicts retain V5.5 versions; review UI changes later.
- Knowledge/R01 and other unapproved branches are not merged.
- Preview: backend/app/legal_b/local_preview.py and local_preview_engine.py; local_preview.html.
- PostgreSQL lab: separate lawvn-local-p0-db, 127.0.0.1:55432, named volume lawvn_local_p0_pgdata on the Docker disk image already located on E. Credentials outside repo.
- Native Python process port 8765. One scheduler, one local operator. New persisted state on E via Docker volume.
- Existing Ollama on loopback port 11434; no model downloads or remote fallback. Existing installed model files are on the legacy Ollama path unless separately relocated.

## Product map
| Feature | Menu/hash | API | Implementation/evidence |
|---|---|---|---|
| AI Workforce | #workforce | agents, routing, dispatch | Postgres registry, hard filters, capacity, fixture budget, assignment epoch |
| Runtime | #runtime | state, work, worker, cancel | Reuses A02/B02/Authority with PgStore adapter; fixture checkpoint, retries and fence |
| Learning | #learning | skills, skills/{id}/approve | SOP fixture candidate and hash approval; prompt inclusion when model selected; no learning gain proved |
| RAG | #rag | retrieve, benchmark | Existing _Bm25 plus TF-IDF and lexical RRF, exact and temporal filter; synthetic documents only |
| Model Lab | #models | models, infer | Existing local Ollama, actual receipts, no cloud fallback |
| Security | #security | security | Fail-closed release; local regression evidence, not full B08 integration |
| Customer | #customer | retrieve | Evidence-only fixture preview |
| Tester | #feedback | feedback | Persistent keep/fix/remove feedback |

## Run and test
PowerShell: `& .\scripts\run_local_p0.ps1`
HTTP smoke: `python scripts/local_p0_http_smoke.py`
The smoke script writes labelled TEST rows to the lab; it skips worker operations when other work is active. It does not publish legal output.
Source fixes in qa.py, bm25.py and eval/gate.py are candidate patches, not proof that every legacy route is fixed. The original V5.5 product build and network browser E2E require separate tests.
No credentials, large weights, actual corpus or raw personal data are committed.
