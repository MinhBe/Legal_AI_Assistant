# Ghi chú tích hợp vào `lawvn-integrated`

**Đã đối chiếu (Claude, 2026-12-02, đọc-chỉ):** `lawvn-integrated` nhánh `demo/interview-agentic` có `backend/app/main.py` dòng 209–213 gọi `app.include_router(...)`; có `frontend/components/chat/Composer.tsx` và `frontend/components/workspace/customer/ChatWorkspace.tsx`; không có route `/asr` hay `/api/voice` nào trùng.

## Mang sang

- Toàn bộ `packages/lawvn-voice/`: `pyproject.toml`, `README.md`, `MERGE.md`, `lawvn_voice/{__init__,_audio,engine,router}.py`, `lawvn_voice/static/lawvn-voice{,-worklet}.js`, `tests/{test_voice.py,ui.cjs}`. Không mang cache, `.venv`, metadata editable hay model.
- Không cần mã demo để dùng package. Nếu muốn mang cả demo: port diff `backend/app/agentic_demo/{api,asr_trace,media,server,speech}.py` và `static/voice.html`; bỏ `dictation.py` và `static/voice-worklet.js` cũ. Mang theo `backend/tests/test_agentic_demo_{dictation,voice}.py`, thay stub Node cũ bằng bộ test JS của package; `scripts/demo/replay_asr_ws.py` bỏ `--lang`. Giữ `/chat/audio` riêng với ASR nhập nháp.

## Điểm gắn ứng viên và rủi ro

1. **Backend:** `backend/app/main.py`, cạnh các `include_router`, gắn `create_router(dependencies=[Depends(...)], on_transcript=...)` với prefix riêng `/api/voice`. Kiểm tra trùng `/asr`/STT hiện hữu. Chọn dependency xác thực thực sự chặn khách, chạy cho cả HTTP và WS. Không mang override vai local; nếu proxy đổi host, kiểm tra cookie, Origin và WebSocket upgrade. Không đưa Bearer vào query string.
2. **Frontend:** `frontend/components/chat/Composer.tsx` (textarea `ta`) và `frontend/components/workspace/customer/ChatWorkspace.tsx` (textarea `inputRef`) là các ứng viên trong worktree nguồn. Xác định trang đang dùng ở đích; chỉ gắn một handler mic, ưu tiên drop trên textarea, giữ đính kèm/chat theo luồng hiện có. Trong React, mount ở effect theo ref, cleanup bằng `destroy()` và nhận `input` vào state. Kiểm thử dispatch, vị trí caret, nút Enter/Gửi khi đang chép, CSP và style focus.
3. **Đóng gói:** cài package trong môi trường backend dùng demo/voice, đặt `LAWVN_VOICE_MODEL` tới thư mục model đã cấp (mount chỉ đọc nếu container). Docker hiện build context `backend/`, và Vercel bundle từ `backend/`: không tự chứa package cùng cấp. Trước khi bật demo trong image, cần đưa package vào build và cài; không mở ASR trên bản online nếu không có model, quyền và cổng tài nguyên. Không đổi hoặc build image trong V6. Một khóa phiên/cache tính theo tiến trình; nhiều worker có thể nhân RAM. Đo RSS/độ trễ thật trước khi bật rộng.
4. **Trace:** hook app chủ chỉ ghi transcript đã qua bộ che PII; giữ nguyên văn ở client, không log partial/tệp gốc. Trace ASR và log chat phải tách riêng. Kiểm thử tránh gửi tự động, không chèn lặp khi fallback, và giữ `/chat/audio` theo hợp đồng cũ.
