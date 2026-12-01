# G3B — Thấy LangGraph + LangChain CHẠY THẬT (Pi dev)

Repo hiện tại (`lawvn-integrated`, nhánh `demo/interview-agentic`, HEAD 787e200). KHÔNG commit/push. Python `.venv/Scripts/python.exe`. KHÔNG đụng `backend/app/legal_b/*` (Minh đang sửa) và worktree `lawvn-voice`.
Nền: `backend/app/agentic_demo/` — graph.py (StateGraph chat, checkpointer), draft_agent.py (tool-calling + interrupt), lc.py (LawRetriever, LCEL, @tool), server.py (FastAPI 8011, header X-Demo-Role), Qdrant server `QDRANT_URL=http://127.0.0.1:6333`, Langfuse local (`DEMO_LANGFUSE_LOCAL=true`).

Minh cần người phỏng vấn NHÌN THẤY năng lực LangGraph/LangChain lúc chạy, không phải sơ đồ tĩnh.

## 1. LangGraph Studio (local)
- Thêm `langgraph.json` ở gốc repo trỏ tới hàm tạo graph chat và draft (factory trả graph đã compile, không checkpointer riêng vì server LangGraph tự lo), `.env` KHÔNG dùng — biến môi trường truyền qua script.
- Cài `langgraph-cli[inmem]` vào `.venv`. Script `scripts/demo/start_studio.ps1` chạy `langgraph dev --host 127.0.0.1 --port 2024 --no-browser` với env cần thiết; in URL Studio.
- Kiểm chứng: `GET http://127.0.0.1:2024/assistants/search` (POST theo API) thấy 2 graph; tạo thread + run chat qua API, lấy được state + history. Ghi rõ trong báo cáo Studio UI có cần đăng nhập LangSmith hay không (đo, không đoán); nếu cần thì vẫn dùng được API server + mục 2.

## 2. Trang "Agent Runner" trên server 8011
- Endpoint SSE `GET /api/demo/run/stream?q=...&mode=chat|draft` (vai developer) dùng `graph.astream_events(..., version="v2")` (hoặc stream_mode `["updates","messages","debug"]`) và đẩy sự kiện rút gọn: node bắt đầu/kết thúc + thời gian, retriever trả về (chunk_id, provision_ref, explain), tool gọi/kết quả (tên tool, tham số rút gọn), token LLM stream, cache hit/miss, guard. Không đẩy PII chưa che.
- Endpoint `GET /api/demo/run/{thread_id}/history`: `get_state_history` → danh sách checkpoint (node, step, keys thay đổi) để thấy checkpointer/time-travel. Draft: `POST /api/demo/run/{thread_id}/resume` để duyệt interrupt ngay trên trang.
- Trang tĩnh `backend/app/agentic_demo/static/runner.html` phục vụ tại `/runner` (không CDN, không innerHTML với dữ liệu server): bên trái sơ đồ node vẽ từ `graph.get_graph()` JSON (SVG tự vẽ đơn giản), node sáng lên khi đang chạy, đổi màu khi xong; bên phải dòng sự kiện thời gian thực (LangGraph node / LangChain retriever / tool / LLM token); dưới là câu trả lời + trích dẫn + nút mở trace Langfuse + bảng checkpoint history. Có nút chạy nhanh các kịch bản: hỏi thường, injection, cache hit, hội thoại 2 lượt, luật sư soạn thảo + duyệt.
- Endpoint `GET /api/demo/graph/{name}` trả cấu trúc graph (nodes/edges) từ `get_graph()` để trang vẽ.

## Kiểm chứng
- Test (LLM giả): SSE trả đủ chuỗi sự kiện theo đúng thứ tự node; history có ≥ số node; resume hoàn tất draft; vai user bị 403.
- Chạy thật: khởi động lại server 8011 bằng `scripts/demo/start_demo.ps1` (dừng process uvicorn `app.agentic_demo.server` cũ trước), mở `/runner` bằng Playwright, chạy kịch bản hỏi thường + draft duyệt, chụp `data/demo/screens/runner-chat.png`, `runner-draft.png` (deviceScaleFactor 2). Chạy được Studio API như mục 1.
- `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`.

Được cài: `langgraph-cli[inmem]`, `sse-starlette` (nếu cần). File < 250 dòng, docstring tiếng Việt ngắn. Tối đa 2 vòng tự sửa mỗi phần; phần kẹt ghi BLOCKED.

Báo cáo `.pi/runs/G3B-REPORT.md`: file, lệnh + kết quả, ảnh chụp, cách mở (URL), Studio có cần đăng nhập không. Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
