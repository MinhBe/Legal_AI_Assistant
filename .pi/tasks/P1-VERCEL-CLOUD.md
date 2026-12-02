# P1 — Bản V5.5 chạy online trên Vercel + Neon, không cần máy Minh (Pi dev — CHỈ chuẩn bị code, KHÔNG deploy)

Repo `lawvn-integrated`, nhánh `demo/interview-agentic`. Commit được (theo `.gitmessage`, dòng cuối `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`), KHÔNG push, KHÔNG chạy `vercel deploy`/`vercel alias`/`vercel env add` (Claude làm), KHÔNG đọc skill ngoài repo (Claude miễn), không in/ghi secret. Python `.venv/Scripts/python.exe`.

## Bối cảnh
- App chuẩn là V5.5 local `backend/app/legal_b/local_v55.py` (cổng 8766): UI V5.5 + trợ lý RAG V7 (`local_v55_rag.py`, `agentic_demo` retriever + temporal `current`), chọn model (`local_model_catalog.py`: unicorn/glm/minimax/deepseek; DAHL gateway; KHÔNG BAO GIỜ deepseek.com), biểu mẫu Word (`agentic_demo/forms`), mic (lawvn-voice, PhoWhisper), OCR (VietOCR). Phụ thuộc local: Postgres lab, Qdrant, E5 ONNX 130 MB, PhoWhisper, VietOCR, Langfuse local, header tài khoản demo không xác thực.
- Vercel (tài khoản `minhbe`, team `eng17`): project `lawvn-app` = static UI (`deploy/app-v55`, rewrite `/api/*` → `https://lawvn-api.vercel.app`), project `lawvn-api` = Python Function từ `backend/` (`backend/vercel.json`, xem `docs/vercel-deploy-plan.md`, `docs/DEPLOY.md`, `neon.ts`, `tools/deploy.py`). Domain chính dự kiến `tuvanluat.vercel.app`.
- Giới hạn Vercel Python Function: ~250 MB giải nén, không GPU, thời gian chạy giới hạn, không trạng thái.

## Việc (thiết kế tối thiểu, chạy được, an toàn)
1. **Chế độ cloud** `LAWVN_RUNTIME=cloud` cho app V5.5: entry ASGI cho Vercel (ví dụ `backend/api/v55.py`) phục vụ UI V5.5 + API cần cho: đăng nhập, trợ lý chat (SSE nếu Vercel hỗ trợ, nếu không thì JSON một lần), `/api/models`, biểu mẫu (admin tải mẫu .docx/PDF có chữ, duyệt; luật sư điền, tải .docx), phản hồi. Tắt/ẩn có thông báo các phần chỉ chạy local (workforce Ollama, PhoWhisper, VietOCR, Langfuse local).
2. **Dữ liệu V7 trên Neon pgvector**: dùng `pg_store.py` sẵn có (schema `agentic_demo`, HNSW + GIN). Embedding truy vấn: E5 multilingual small **lượng tử hoá int8 ONNX** (đặt trong bundle, kiểm kích thước) + `onnxruntime` CPU; script `scripts/deploy/export_e5_int8.py` và `scripts/deploy/load_neon_v7.py` (nạp lại corpus V7 + vector tạo bằng chính model int8 để nhất quán + payload hiệu lực; đọc `NEON_DATABASE_URL` từ env, không in). BM25: tính trong Function từ bảng chunks (2.223 đoạn) hoặc dùng tsvector GIN của Postgres — chọn cách nhẹ, giữ RRF + explain. Đo lại recall@5 hybrid trên holdout với int8 (so với 62,9%/61,3% local).
3. **LLM**: Unicorn Kaggle là mặc định khi online — URL tunnel đổi mỗi phiên nên lưu ở bảng Neon `runtime_config` (key `unicorn_endpoint`), API đọc có cache 30 s; khoá Unicorn và token DAHL là biến môi trường Vercel (`LAWVN_UNICORN_KEY`, `DAHL_TOKENS`). Cập nhật `scripts/demo/use_unicorn.ps1` để ghi thêm endpoint vào Neon khi có `NEON_DATABASE_URL`. Unicorn offline → GLM → MiniMax (tự chuyển khi 429).
4. **Mic online**: dùng Web Speech API của trình duyệt (`vi-VN`, realtime) làm mặc định khi không có `/api/voice` server; giữ lawvn-voice cho bản local. OCR ảnh/scan online: tắt có thông báo; PDF/DOCX có chữ vẫn đọc.
5. **Xác thực thật cho bản công khai**: không dùng header `X-LawVN-Demo-Account` trên cloud. Đăng nhập tài khoản demo bằng mật khẩu (hash trong Neon, mật khẩu đặt qua env lúc seed, không ghi vào repo) → cookie ký HttpOnly/SameSite; admin/luật sư/người dùng/dev đúng quyền; giới hạn tần suất chat theo IP/tài khoản; giới hạn kích thước upload.
6. **Cấu hình Vercel**: cập nhật `backend/vercel.json` (functions, includeFiles model int8, excludeFiles nặng), `requirements` riêng cho cloud (`backend/requirements-vercel.txt`, không torch), `deploy/app-v55` (static) hoặc phục vụ UI từ Function — chọn cách ít rủi ro, ghi lý do. Giữ `/graph` nếu đang có trên domain chính.
7. **Runbook** `docs/deploy/vercel-v55.md`: các biến môi trường (tên, không giá trị), lệnh Claude chạy theo thứ tự (nạp Neon, `vercel env add`, deploy preview, smoke test, `vercel alias set` lên `tuvanluat.vercel.app`, rollback về deployment cũ), danh sách phần không online được và vì sao.

## Kiểm chứng
- Test stub cho chế độ cloud: không import torch/faster-whisper/vietocr khi `LAWVN_RUNTIME=cloud`; đăng nhập + phân quyền; chat RAG với pgvector (DB test hoặc stub); runtime_config Unicorn; Web Speech fallback có trong UI; đo kích thước bundle ước tính (`pip install --target` vào thư mục tạm + model int8) < 240 MB.
- Chạy `uvicorn` local với `LAWVN_RUNTIME=cloud` trỏ Postgres lab (giả Neon) để smoke test end-to-end; KHÔNG dùng secret thật trong test.
- Toàn bộ test cũ vẫn pass.

Báo cáo `.pi/runs/P1-REPORT.md` (commit, kích thước bundle, recall int8, danh sách lệnh deploy cho Claude). Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
