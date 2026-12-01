# V1 — Giọng nói + OCR tiếng Việt + khách nước ngoài, bản chạy riêng cổng 9000 (Pi dev)

Repo hiện tại là worktree `E:\LawVN-Lab\source\lawvn-voice`, nhánh `demo/voice-ocr` (tách từ `demo/interview-agentic` @787e200). KHÔNG commit/push. KHÔNG đụng thư mục `E:\LawVN-Lab\source\lawvn-integrated` (bản 8011 đang chạy).
Python: `.venv/Scripts/python.exe` trong worktree (gọi tắt PY; đã nối sẵn gói của bản chính; pip install vào đây, không gỡ/nâng gói có sẵn).
Nền có sẵn: `backend/app/agentic_demo/` (LangGraph chat/draft, guard, LangChain, Langfuse, server.py local), Qdrant server `http://127.0.0.1:6333` (collection hiện có — KHÔNG xoá/ghi đè collection đó), Langfuse `127.0.0.1:3002` (khoá: `data/demo/langfuse_local.keys`, bật bằng `DEMO_LANGFUSE_LOCAL=true`). Dữ liệu local đã copy: `data/demo/corpus`, `data/demo/eval`, `data/models/semantic-e5-small` (đây là multilingual-e5-small ONNX, đã đa ngữ).
Code sẵn để TÁI DÙNG (đọc trước): `backend/app/audio/transcribe.py` (faster-whisper nạp lười), `backend/app/audio/convert.py`, `backend/app/audio/spoken_pii.py`, `backend/app/upload/extract.py` (trích văn bản/OCR).

## Mục tiêu
Khách hàng: bấm nút ghi âm HOẶC kéo thả file (ảnh/PDF scan/docx/âm thanh) vào hội thoại → văn bản → đi qua guard → LangGraph chat như hiện có. Khách nước ngoài hỏi tiếng Anh vẫn tìm được luật Việt và nhận trả lời bằng ngôn ngữ của họ.

## Việc
1. **ASR** `backend/app/agentic_demo/speech.py`: model Hugging Face có sẵn, CPU nhẹ: ưu tiên faster-whisper `small` (CTranslate2 int8, `language="vi"` mặc định, tự phát hiện khi không chắc); có thể cấu hình sang PhoWhisper qua biến môi trường. Giới hạn độ dài (≤ 120 s) và kích thước file, chuyển định dạng bằng `audio/convert.py`. Che PII lời nói bằng `spoken_pii.py` trước khi vào guard.
2. **OCR** `backend/app/agentic_demo/ocr.py`: ảnh/PDF scan tiếng Việt. Ưu tiên tái dùng `upload/extract.py`; engine OCR chọn bản nhẹ, giữ dấu tiếng Việt tốt: PaddleOCR PP-OCRv5 mobile det + `latin_PP-OCRv5_mobile_rec` (đã có trong cache HF của máy), hoặc RapidOCR ONNX nếu Paddle quá nặng. Ghi trong báo cáo vì sao chọn. PDF có lớp chữ thì trích trực tiếp, không OCR.
3. **Đa ngữ** `backend/app/agentic_demo/lang.py`: phát hiện ngôn ngữ câu hỏi (thư viện nhẹ, offline). Truy xuất dùng chính multilingual-e5 hiện có (cross-lingual) + BM25 trên bản dịch từ khoá nếu cần; prompt yêu cầu trả lời bằng ngôn ngữ người hỏi, trích dẫn giữ nguyên Điều tiếng Việt. Đo nhanh: 30 câu holdout dịch sang tiếng Anh (dịch bằng LLM đang cấu hình, lưu file `data/demo/eval/holdout_en30.jsonl`) → recall@5 dense/hybrid so với bản Việt; ghi bảng.
4. **LangGraph**: thêm node `ingest` đầu graph chat (input type text|audio|file → text + metadata nguồn), node `detect_lang`; trace/Langfuse ghi span ASR/OCR (thời lượng, số ký tự, ngôn ngữ, model) — không ghi nội dung thô chưa che.
5. **API** (router demo): `POST /api/demo/chat/audio` (multipart), `POST /api/demo/chat/file` (multipart: ảnh/pdf/docx), kiểm MIME bằng nội dung file, giới hạn kích thước (audio 15 MB, file 10 MB), file tạm xoá sau xử lý.
6. **Bản chạy riêng cổng 9000**: `scripts/demo/start_voice_demo.ps1` chạy server của worktree này trên `127.0.0.1:9000` (`QDRANT_URL` server dùng chung, Langfuse dùng chung với tag `variant=voice`). Thêm trang thử tối giản `backend/app/agentic_demo/static/voice.html` phục vụ tại `/` : ô chat, nút ghi âm (MediaRecorder), vùng kéo thả file, chọn vai, hiện câu trả lời + trích dẫn + kết quả guard + liên kết trace. Không innerHTML với dữ liệu server; không CDN.
7. **Test** (không cần model thật, dùng stub): định tuyến audio/file/text, giới hạn kích thước, MIME giả mạo bị từ chối, phát hiện ngôn ngữ, ingest node. Chạy cùng test agentic_demo cũ: `cd backend && PY -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`.
8. **Chạy thật 1 lần**: một file âm thanh tiếng Việt ngắn (tự tạo bằng TTS offline nếu có, nếu không thì dùng file mẫu sẵn trong repo nếu có; không tải dữ liệu người khác), một ảnh văn bản tiếng Việt (tự render bằng PIL từ một đoạn trong corpus), một câu tiếng Anh. Ghi kết quả.

## Ràng buộc
- Được tải model từ Hugging Face (faster-whisper small, model OCR nếu cache thiếu) vào `E:\LawVN-Lab\cache\huggingface` (đặt `HF_HOME`). Được `pip install` vào PY: `faster-whisper`, `paddleocr`+`paddlepaddle` CPU HOẶC `rapidocr-onnxruntime`, `langdetect` hoặc `lingua-language-detector`, `python-multipart` (nếu thiếu). Không cài gì khác; thêm vào `backend/requirements-local.txt`.
- Máy: CPU/RAM tối đa 85%; `cpu_threads` ≤ 4; một model nạp lười, dùng lại.
- Không đọc/in `.env` và file khoá. File < 250 dòng, docstring tiếng Việt ngắn nói vì sao.
- Tối đa 2 vòng tự sửa mỗi phần; phần kẹt ghi BLOCKED và làm phần khác.

## Báo cáo `.pi/runs/V1-REPORT.md`
File, model chọn + lý do + dung lượng, lệnh + kết quả (pytest, chạy thật, bảng recall EN vs VI), cách mở bản 9000. Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
