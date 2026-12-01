# G3C — Mọi thứ chạy qua công cụ chính thức của LangGraph (Pi dev)

Repo `lawvn-integrated`, nhánh `demo/interview-agentic`. KHÔNG commit/push. Python `.venv/Scripts/python.exe`. Không sửa `backend/app/legal_b/*`. Đã có: `langgraph.json` (graph `chat`, `draft`), `backend/app/agentic_demo/studio.py`, `scripts/demo/start_studio.ps1` (`langgraph dev` cổng 2024), trang Runner (`runner.py`, `static/runner.*`) đang dùng SSE tự viết.

## 1. Runner dùng LangGraph Server qua `langgraph-sdk`
- Runner (backend proxy hoặc JS gọi thẳng 2024 — chọn cách an toàn hơn, giữ phân quyền vai developer) dùng API chuẩn: `assistants.search`, `threads.create`, `runs.stream(stream_mode=["updates","messages-tuple","debug"])`, `threads.get_state`, `threads.get_history`, resume interrupt bằng `Command(resume=...)`. Giữ fallback endpoint cũ khi 2024 tắt, ghi rõ trên trang đang dùng nguồn nào.
- Đảm bảo graph trên server có guard/cache/trace Langfuse như bản API (truyền callback Langfuse qua config hoặc trong graph factory).

## 2. Agent Chat UI chính thức (langchain-ai/agent-chat-ui)
- Clone repo chính thức vào `E:\LawVN-Lab\apps\agent-chat-ui` (ngoài repo dự án; ghi commit hash), cài bằng `npm ci` hoặc `pnpm i` theo README, cấu hình `NEXT_PUBLIC_API_URL=http://127.0.0.1:2024`, `NEXT_PUBLIC_ASSISTANT_ID=chat`, chạy dev ở `127.0.0.1:3005`. Script `scripts/demo/start_chat_ui.ps1`. Không gửi telemetry nếu có tùy chọn tắt.
- Kiểm chứng: hỏi 1 câu thường, 1 câu injection, 1 yêu cầu soạn thảo với assistant `draft` có interrupt → duyệt trong UI. Chụp `data/demo/screens/chat-ui-*.png` (Chrome CDP như G3B, deviceScaleFactor 2).

## 3. Tài liệu ngắn `docs/interview-demo/langgraph-tooling.md`
Bảng: công cụ (LangGraph library, CLI `langgraph dev`, LangGraph Server API, Studio, Agent Chat UI, langgraph-sdk) → dùng ở đâu trong dự án → URL/lệnh mở → nói gì khi phỏng vấn (1–2 câu).

## Ràng buộc
- Được cài: `langgraph-sdk` (Python), Node package của agent-chat-ui theo lockfile của nó. Không cài global. LLM: môi trường dùng `scripts/demo/start_demo.ps1` mặc định (DAHL). Server 2024 phải khởi động với cùng biến LLM DAHL (cập nhật `start_studio.ps1` như `start_demo.ps1`), KHÔNG dùng DeepSeek trực tiếp.
- Test stub cho proxy/SDK; `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`. Tối đa 2 vòng tự sửa mỗi phần.

Báo cáo `.pi/runs/G3C-REPORT.md`; dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
