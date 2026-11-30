# RF-B04 ROUND_3 — Full-stack Agent Observability

> **Research handover only. No LawVN production integration, no automatic deployment.**
>
> Status: `RUN_TESTED` (isolated components), `READY_FOR_REVIEW` (handover), **`BLOCKED` (critical integration gates)**. This document lives solely in the dedicated `research/rf-b04-round3-handover` branch and does not change `main`.

## Exact source provenance

- Original R2 source commit: `4e381299a0711ba4ac25c6f701e2b2f510ef50ca`
- R3 independent prototype commit: `2a2d7fcd4f0b1ac26434f6fba4e6d81671a6154e`, parent R2 above
- LawVN source examined: `d10b3e4d5fe4d26bdca25a87ff099226800c2f93`.
- **The R3 SHA above belongs to the independent research Git bundle, not this LawVN Git branch.** The complete independent history must be restored from the bundle; do not assume `git checkout 2a2d7fcd` will work in the LawVN repo.

## Immutable research handover

[RF-B04 Shared Context Page](https://chatgpt.com/space/page_7ac639e482988191907c6d5871de9abb) — contains:

- R3 complete Git source/evidence ZIP, **3,740,312 bytes**, SHA-256 `64c1d6c8e5c760340b28a65fcc227026c41399bc97d2fdbbf06eb5e08ff4092b`
- Git bundle containing complete R2/R3 history; source ZIP
- Full technical report, manifest, raw measurements, Playwright trace, 9 genuine browser screenshots and R2 synthetic evidence SQLite
- Exact LawVN integration seam research and `LAWVN_INSTRUMENTATION_R3` opt-in adapter, **not yet applied to LawVN**

## Evidence and acceptance matrix

- New Python tests **15/15 PASS**; inherited Node projection tests **10/10 PASS**
- Two-process/context propagation **6/6 PASS**; Chromium historical UI projection **17/17 PASS** with 9 images
- Instrumentation on/off: 500 paired synthetic CPU samples. **Not LawVN production overhead.**
- Strict compatibility: **PASS/N 27/47**, **tested/N 27/47**, **12 BLOCKED**, **8 UNTESTED**. Critical gates remain open.
- No real model inference endpoint, no OTLP collector, no production ACL, no direct Chromium HTTP E2E; read-only browser replays actual persisted **R2** lab events.

## LawVN source findings independently rechecked through connected GitHub

At the pinned LawVN SHA:
- `backend/app/llm/router.py::LLMRouter.stream` (lines 681–720) yields text via `_stream_claude`, `_stream_openai` (and special Dahl race path). It does not call `metrics.record_llm` in those streaming paths.
- `_stream_openai` (lines 722–737) iterates SDK chat-completion chunks and extracts text `delta`; `_stream_claude` (lines 740–750) yields from `s.text_stream`. A provider adapter must handle those actual **string** payloads rather than assuming the R3 normalized-dict fixture format.
- `backend/app/obs/metrics.py::record_llm` already owns request-level model metrics. Do not introduce another competing metrics database.
- The existing QA `done` event may precede request-level record/risk; do not mark a whole request terminal until route-level finalization.
- `frontend/lib/sse.ts`, `frontend/lib/chat/useChat.ts`, `backend/app/api/routes.py`, `backend/app/llm/context.py` were read at the pinned reference SHA. Preserve their current behavior until a branch-specific, regression-tested patch is approved.

## Integration and security

Future work belongs in reviewable, feature-flagged, narrowly scoped patches on separate branches. Runtime state belongs to RF-B03, retrieval/evidence to RF-B06, model serving metadata to RF-B07, ACL/security gates to RF-B08. RF-B04 may project evidence, never own parallel Case/Task/Artifact/Approval state. Do not log secrets, raw prompts, case documents or personal data. Unknown token counts/cost/TTFT must remain missing, not zero.

**This GitHub file is a durable pointer and source-audit receipt only; the actual R3 source is in the independent Git bundle linked from the Space Page.** No Vercel preview has been created.
