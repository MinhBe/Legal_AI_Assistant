# V6 — Đóng gói đọc chính tả tiếng Việt thành package (Pi dev)

Worktree hiện tại, nhánh `demo/voice-ocr` (mới nhất d92b7a2; đọc `.pi/runs/V4-REPORT.md`). Tạo nhánh mới `feat/voice-dictation-package` từ HEAD rồi làm trên đó. KHÔNG commit/push, KHÔNG merge, không đụng `E:\LawVN-Lab\source\lawvn-integrated`, không dừng/khởi động server 9000/9001/8011, không tải model, không cài gói mới ngoài `pip install -e` chính package này vào `.venv`.

Minh đã duyệt module đọc chính tả. Yêu cầu: đóng gói để sau này merge vào code chính; CHỈ giữ tính năng ghi âm real time + kéo thả file ghi âm; KHÔNG có chọn vai, KHÔNG chọn ngôn ngữ (mặc định tiếng Việt, PhoWhisper). Ở bất kỳ ô chat nào: nhấn mic → chữ hiện dần (real time) vào ô nhập, hoặc kéo thả file ghi âm → chữ vào ô nhập. Chỉ chép lời nguyên văn, không viết lại, không gửi chat thay người dùng.

1. **Package** `packages/lawvn-voice/` (pyproject, tên import `lawvn_voice`, không phụ thuộc `app.*`):
   - `engine.py`: faster-whisper với model `LAWVN_VOICE_MODEL` (mặc định `E:\LawVN-Lab\models\phowhisper-small-ct2`), `language='vi'` cố định, CPU int8, nạp lười, khoá 1 lượt giải mã, giải phóng sau 10 phút rảnh. `transcribe_file(bytes, mime)` (ffmpeg/PyAV như `app/audio/convert.py` hiện dùng, chép phần cần sang) và `transcribe_pcm(pcm, beam_size)`.
   - `router.py`: `create_router(*, dependencies=(), on_transcript=None) -> APIRouter` với `POST /asr` (multipart, giới hạn 15 MiB/120 s) và `WS /asr/stream` (giao thức PCM int16 16 kHz như V4: partial/final/stop/busy, 120 s, 1 phiên). Trả nguyên văn. `on_transcript(kind, text, info)` là hook tuỳ chọn để app chủ tự ghi trace/che PII; package không tự gọi Langfuse.
   - `static/lawvn-voice.js` + `static/lawvn-voice-worklet.js`: web component hoặc hàm `attachVoice(textarea, {baseUrl})` gắn nút mic cạnh ô nhập và vùng thả file lên ô nhập; partial hiện mờ, final chèn tại con trỏ; fallback POST khi WS lỗi; báo lỗi micro có lý do (như d92b7a2). Không phụ thuộc framework, không CDN. `router` có route phục vụ 2 file tĩnh này.
   - `README.md` (tiếng Việt, ngắn): cài `pip install -e packages/lawvn-voice`, 5 dòng gắn vào FastAPI (`app.include_router(create_router(dependencies=[Depends(current_user)]), prefix="/api/voice")`), 2 dòng gắn vào HTML, biến môi trường, giao thức WS, yêu cầu RAM (~450 MB).
   - `tests/`: model giả, test router HTTP + WS (partial/final/stop/busy/giới hạn), test JS bằng node như `backend/tests/agentic_demo_dictation_ui.cjs`.
2. **Demo dùng package**: `backend/app/agentic_demo` chuyển sang dùng `lawvn_voice` cho `/api/demo/asr` và stream (giữ hook che PII + trace V4 qua `on_transcript`), `voice.html` dùng `attachVoice` và bỏ dropdown vai/ngôn ngữ của phần mic. Xoá code trùng trong `dictation.py`/`speech.py` nếu package đã thay. Chat bằng file ghi âm (`/chat/audio`) giữ nguyên.
3. **Ghi chú merge**: `packages/lawvn-voice/MERGE.md` liệt kê file cần mang sang `lawvn-integrated`, chỗ gắn router/JS trong app chính (đọc `lawvn-integrated` CHỈ ĐỂ XEM, không sửa), rủi ro xung đột.
4. Chạy `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py` và test của package.

Tối đa 2 vòng tự sửa mỗi phần; phần kẹt ghi BLOCKED.

Báo cáo `.pi/runs/V6-REPORT.md`: cây file package, API, kết quả test. Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
