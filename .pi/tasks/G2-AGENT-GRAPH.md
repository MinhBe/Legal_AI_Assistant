# G2 — Agent LangGraph + lọc prompt + trace/cache (Pi dev)

Repo hiện tại, nhánh `demo/interview-agentic`. KHÔNG commit/push. Chỉ làm trong repo. Python: `.venv/Scripts/python.exe`.
Nền đã có (G1, commit ecc0968): `backend/app/agentic_demo/retriever.py` (hybrid BM25+dense, RRF, `explain`), Qdrant local `data/demo/qdrant`, corpus `data/demo/corpus/` (chunks, kg_nodes, kg_edges, eval).

## Trước khi code
Đọc nhanh để TÁI SỬ DỤNG, không viết lại: bộ chặn prompt/PII hiện có (tìm trong `backend/app/gateway`, `backend/app/agent`, `backend/app/intake`), client LLM (`backend/app/llm`), Langfuse hiện có (`backend/app/obs`), semantic cache (`backend/app/legal_b/local_semantic_cache.py`, chỉ import, không sửa), thư viện template/skill (`backend/app/templates_lib`, `backend/app/docgen`, `backend/app/legal_b/local_skill_document.py`). Ghi ngắn trong báo cáo cái gì được tái sử dụng.

## Việc cần làm (trong `backend/app/agentic_demo/`)
1. `guard.py` — lọc TRƯỚC khi gọi LLM, trả `GuardResult(action=allow|mask|block, reasons[], masked_text, keywords[], tokens_before, tokens_after)`:
   - từ miệt thị/thô tục tiếng Việt (danh sách trong `data/guard_terms.yaml`, có biến thể không dấu/leetspeak) → mask hoặc block;
   - prompt injection/khai thác (bỏ qua chỉ dẫn, lộ system prompt, đòi khoá, jailbreak vai) → block;
   - PII (CCCD, SĐT, email) → mask;
   - rút từ khoá (tách từ underthesea nếu có, fallback regex; bỏ stopword) → `compact_query` để giảm token; ghi số token ước lượng trước/sau.
2. `graph.py` — LangGraph `StateGraph` cho chat: `guard → cache_lookup → retrieve → answer → cache_write`, nhánh `block` kết thúc sớm có lời từ chối lịch sự; `answer` bắt buộc trích dẫn chunk_id/Điều, nếu điểm truy xuất thấp hơn ngưỡng thì từ chối "không đủ căn cứ". Prompt dùng LangChain `ChatPromptTemplate`. LLM qua client sẵn có; test dùng LLM giả.
3. Graph soạn thảo cho luật sư `draft_graph`: `pick_skill_or_template → retrieve_basis → draft → self_check (trích dẫn có thật trong corpus)` → trả bản nháp markdown + danh sách căn cứ.
4. `tracing.py` — mỗi lượt chạy có `trace_id`; mỗi node ghi span: input/output rút gọn, thời gian, `explain` từng chunk (vì sao được chọn), semantic cache `hit|miss|write`, token usage và prompt-cache `cache_read_tokens`/`cache_write_tokens` nếu provider trả về (không có thì ghi null, không bịa). Gửi Langfuse (SDK v2, callback LangChain) khi `LANGFUSE_ENABLED=true`; LUÔN ghi bản local `data/demo/traces/<trace_id>.json` để UI developer đọc khi không có Langfuse.
5. `api.py` — FastAPI router `/api/demo`, gắn vào app chính bằng 1 dòng include: `POST /chat`, `POST /draft`, `GET /trace/{trace_id}`, `GET /traces?limit=`, `GET /rag/debug?q=` (chỉ truy xuất + explain), `GET /kg?node_id=&depth=1` (lân cận từ kg_nodes/kg_edges), `GET /cache/stats`. Phân quyền theo vai `developer|admin|lawyer|user` bằng dependency (tái dùng auth sẵn có nếu hợp; nếu không: header `X-Demo-Role` CHỈ khi `DEMO_MODE=true`, ghi rõ là cơ chế demo). trace/rag/kg/cache chỉ cho developer; draft cho lawyer.
6. Test `backend/tests/test_agentic_demo_graph.py`: guard (miệt thị, injection, PII, keyword giảm token), luồng block, luồng trả lời có trích dẫn, từ chối khi thiếu căn cứ, cache hit lần 2, trace file được ghi, phân quyền 403.

## Ràng buộc
- Chỉ cài khi thiếu: `langgraph`, `langfuse>=2.50,<3`, `underthesea`, `pyyaml` (đã liệt kê trong requirements-local).
- Không đọc/in `.env`; khoá chỉ đọc từ biến môi trường bằng code. Không log nội dung PII chưa mask vào trace.
- Không sửa `deploy/app-v55`, `backend/app/legal_b`. Mỗi file < 250 dòng, docstring tiếng Việt ngắn nói vì sao.
- Một lần chạy thật end-to-end bằng LLM sẵn có nếu biến môi trường có sẵn; nếu không có thì chỉ test với LLM giả và ghi rõ.
- Tối đa 2 vòng tự sửa khi test fail.

## Báo cáo `.pi/runs/G2-REPORT.md`
File, cái tái sử dụng, lệnh + kết quả (pytest, ví dụ 1 trace rút gọn), vấn đề còn lại. Dòng cuối `STATUS: DONE` hoặc `STATUS: BLOCKED <lý do>`.
