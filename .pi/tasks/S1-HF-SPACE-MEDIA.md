# S1 — HF Space CPU free cho PhoWhisper (ASR) + VietOCR (OCR) để bản Vercel dùng online (Pi dev — chuẩn bị, KHÔNG đẩy lên HF)

Repo `lawvn-integrated`, nhánh `demo/interview-agentic`. Commit được (theo `.gitmessage`, dòng cuối `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`), KHÔNG push, KHÔNG chạy lệnh `hf`/`huggingface-cli` upload (Claude làm khi có token). KHÔNG đọc skill ngoài repo (Claude miễn). Job P1 đang sửa `backend/app/legal_b/*`, `backend/api/*`, `backend/vercel.json` — KHÔNG sửa các file đó; chỉ làm trong `deploy/hf-space-media/` và một module client mới `backend/app/agentic_demo/media_remote.py` + test của nó.

## Việc
1. `deploy/hf-space-media/` (Space Docker, `README.md` front-matter `sdk: docker`, `app_port: 7860`, hardware CPU basic):
   - `app.py` FastAPI: `POST /asr` (multipart audio ≤ 15 MB/120 s; webm/ogg/wav/mp3 → ffmpeg 16 kHz mono) dùng faster-whisper với model PhoWhisper-small dạng CTranslate2 (repo model cấu hình bằng biến `ASR_MODEL_REPO`; tái dùng cách convert ở `scripts/demo/convert_phowhisper.ps1` — ghi rõ: bản ct2 local ở `E:\LawVN-Lab\models\phowhisper-small-ct2` sẽ được Claude upload thành repo model private, Space tải bằng `HF_TOKEN` secret); `POST /ocr` (ảnh png/jpg/webp/tif ≤ 10 MB, PDF scan ≤ 10 trang) dùng pipeline đang có trong `backend/app/agentic_demo/ocr.py` (PP-OCRv5 det + VietOCR rec) — copy tối thiểu, không phụ thuộc phần còn lại của backend; `GET /health`. Xác thực `Authorization: Bearer` so với secret `MEDIA_API_KEY` (so sánh hằng thời gian); giới hạn đồng thời 1, hàng đợi ngắn, nạp model lười và giữ lại; `cpu_threads=2`.
   - `Dockerfile` (python slim + ffmpeg, torch CPU nếu VietOCR cần — chọn bản CPU wheel nhỏ nhất), `requirements.txt` ghim version.
   - Ghi trong README: thời gian khởi động lạnh, RAM ước tính, tốc độ đo được.
2. Chạy thử local bằng Python (không docker): khởi động app trên 127.0.0.1:7861 với model local, gửi 1 file wav trong repo (`frontend/public/demo/ghi-am-mau.wav`) và 1 ảnh render từ corpus → đo thời gian, RAM; dừng server sau khi đo.
3. `backend/app/agentic_demo/media_remote.py`: client gọi Space (`MEDIA_SPACE_URL`, khoá từ biến `MEDIA_API_KEY`), timeout dài cho lần đánh thức (90 s), trả lỗi rõ khi Space ngủ/lỗi; test stub.
4. `docs/deploy/hf-space-media.md`: lệnh Claude chạy (tạo repo model private cho PhoWhisper ct2, tạo Space, đặt secret, upload), cách P1/Vercel cấu hình `MEDIA_SPACE_URL`.

Không in/ghi secret. File < 250 dòng. Tối đa 2 vòng tự sửa mỗi phần.

Báo cáo `.pi/runs/S1-REPORT.md` (commit, số đo local). Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
