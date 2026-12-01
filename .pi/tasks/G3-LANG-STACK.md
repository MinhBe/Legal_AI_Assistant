# G3 — Thể hiện rõ LangChain + LangGraph + Langfuse (Pi dev) — KHÔNG làm UI

Repo hiện tại, nhánh `demo/interview-agentic`. KHÔNG commit/push. Python `.venv/Scripts/python.exe`.
Nền: `backend/app/agentic_demo/` (G2, commit 432e541): guard, graph (StateGraph chat + draft), generation, llm, cache, tracing (JSON local + Langfuse v2 qua `app.obs.lf`), api. Minh tự làm UI; việc của G3 là làm cho 3 thư viện được dùng ĐÚNG CÁCH, rõ ràng, giải thích được khi phỏng vấn.
KHÔNG sửa `backend/app/agentic_demo/retriever.py` và `scripts/demo/build_corpus.py|index_qdrant.py|eval_retrieval.py` (job khác đang sửa) — bọc lại bằng file mới.

## 1. LangChain (file `lc.py`)
- `LawRetriever(BaseRetriever)` bọc `HybridRetriever`, trả `Document` có metadata `explain`.
- Chain LCEL: `ChatPromptTemplate | chat_model | parser` (structured output: answer + citations), dùng trong node answer thay chuỗi tự ghép nếu hiện chưa vậy.
- Tools `@tool`: `search_law(query)`, `get_provision(chunk_id)`, `kg_neighbors(node_id)`, `list_templates()`, `load_template(id)`.
- Chat model: adapter LangChain cho provider đang có (ưu tiên `langchain-openai` `ChatOpenAI` với base_url OpenAI-compatible từ cấu hình hiện có; được cài `langchain-openai`). Khoá chỉ đọc qua cấu hình/biến môi trường bằng code.

## 2. LangGraph (sửa `graph.py`, có thể tách `draft_agent.py`)
- Chat graph giữ luồng guard → cache → retrieve → answer → cache_write, dùng conditional edges; thêm checkpointer (`MemorySaver`, tuỳ chọn Postgres nếu có sẵn `langgraph-checkpoint-postgres`) để hội thoại nhiều lượt theo `thread_id`.
- Draft agent cho luật sư: node agent dùng tool-calling (bind_tools các tool ở trên) tự quyết dùng skill/template và tra căn cứ, vòng lặp tool có giới hạn bước; sau bản nháp có `interrupt()` human-in-the-loop: luật sư duyệt/sửa rồi `Command(resume=...)` để hoàn tất. Self-check trích dẫn có thật.
- Streaming: hàm `stream_events` cho thấy từng node chạy.
- Xuất sơ đồ: `scripts/demo/export_graphs.py` ghi Mermaid của từng graph (`get_graph().draw_mermaid()`) vào `docs/interview-demo/graphs.md`.

## 3. Langfuse (local, SDK v2)
- Dựng Langfuse local: `docker-compose.yml` profile `obs` dùng image `langfuse/langfuse:2` ĐÃ CÓ (không pull image khác). Tìm cách dùng Postgres đang chạy (`lawvn-local-p0-db`) hoặc service postgres trong compose; DB riêng tên `langfuse`. Khởi tạo headless bằng biến `LANGFUSE_INIT_*` nếu bản v2 hỗ trợ; khoá public/secret local chỉ cho demo, lưu ở `data/demo/langfuse_local.keys` (gitignore), KHÔNG ghi vào báo cáo hay code. Không `docker compose down`, không xoá volume.
- Dùng `langfuse.callback.CallbackHandler` truyền vào `config={"callbacks": [...]}` khi invoke graph → trace native từng node/LLM/tool; giữ thêm metadata: explain từng chunk, cache hit/miss/write, usage gồm cache_read/cache_write tokens; `session_id`=thread_id, `user_id`=vai.
- Prompt management: prompt chat + draft đăng ký vào Langfuse (có version), code lấy theo tên, fallback prompt local nếu Langfuse tắt.
- Scores + Datasets: `scripts/demo/langfuse_eval.py` đẩy 30 câu holdout vào dataset `lawvn-holdout-30`, chạy graph, chấm `retrieval_hit@5`, `citation_valid`, `refused` → gửi score; in bảng tổng.
- Vẫn giữ trace JSON local khi Langfuse tắt.

## 4. Kịch bản trình diễn `scripts/demo/run_showcase.py`
Chạy tuần tự, in gọn ra console + link trace: (a) câu hỏi bình thường, (b) prompt injection bị chặn, (c) từ miệt thị bị che/chặn, (d) PII bị che, (e) hỏi lại → cache hit, (f) hội thoại 2 lượt nhớ ngữ cảnh (checkpointer), (g) luật sư soạn thảo → interrupt → duyệt → hoàn tất, (h) câu ngoài căn cứ → từ chối.

## Ràng buộc
- Được cài: `langchain-openai`, `langgraph-checkpoint` (nếu thiếu). Không cài gì khác.
- Không đọc/in `.env`. Không log PII chưa mask. File < 250 dòng, docstring tiếng Việt ngắn nói vì sao.
- Test (LLM giả): tools, LawRetriever, interrupt/resume, checkpointer nhớ lượt, callback được gắn. Chạy `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`.
- Chạy thật `run_showcase.py` 1 lần và `langfuse_eval.py` 1 lần nếu Langfuse lên được.
- Tối đa 2 vòng tự sửa mỗi phần; phần nào kẹt thì ghi BLOCKED phần đó và làm tiếp phần khác.

## Báo cáo `.pi/runs/G3-REPORT.md`
File, lệnh + kết quả, output showcase rút gọn, bảng score Langfuse, cách mở Langfuse (URL, nơi lấy khoá local), vấn đề còn lại. Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
