# V2 — Hoàn thiện V1 (Pi dev)

Worktree hiện tại, nhánh `demo/voice-ocr` (V1 đã commit 894a1ac). Đọc `.pi/runs/V1-REPORT.md` trước. KHÔNG commit/push, không đụng `E:\LawVN-Lab\source\lawvn-integrated`. Python `.venv/Scripts/python.exe`. Server 9000 đang chạy — khởi động lại bằng `scripts/demo/start_voice_demo.ps1` sau khi sửa.

1. **OCR giữ dấu tiếng Việt**: nhận dạng dòng bằng model có tiếng Việt trên Hugging Face, nhẹ CPU — ưu tiên VietOCR (`vgg_transformer` hoặc `vgg_seq2seq`) kết hợp detector PP-OCRv5 mobile đang có; nếu không ổn, thử model rec PaddleOCR hỗ trợ tiếng Việt. Đo CER trên 10 ảnh tự render từ corpus (font có dấu, 2 cỡ chữ, 1 ảnh xoay nhẹ/mờ) trước/sau; mục tiêu câu hỏi qua ảnh trả `ok` có trích dẫn.
2. **PDF thật**: cài `pypdfium2` (đã có trong requirements-local). Test PDF có lớp chữ (tự tạo bằng python-docx→? hoặc reportlab nếu đã cài; nếu không thì PDF tạo bằng pypdfium2/PIL) và PDF scan (ảnh→PDF).
3. **Recall tiếng Anh**: câu hỏi không phải tiếng Việt → dịch sang tiếng Việt bằng LLM (cache theo câu) rồi chạy hybrid trên bản dịch; dense có thể giữ câu gốc + bản dịch (RRF 3 nhánh). Đo lại bảng 30 câu EN (dense/hybrid/hybrid+dịch). Trace ghi bước dịch.
4. **RAM ≤ 85%**: LLM cho bản 9000 mặc định dùng cùng provider cloud của bản 8011 (cấu hình sẵn có), Ollama chỉ là tuỳ chọn; ASR/OCR nạp lười, giải phóng model OCR khi rảnh > 10 phút. Đo lại đỉnh RAM/CPU 3 lượt (audio/file/en).
5. **WAV tiếng Việt**: không tự tải dữ liệu giọng nói. Thêm hướng dẫn 3 dòng trong báo cáo để Minh tự ghi âm trên trang 9000; nếu có TTS tiếng Việt offline sẵn trên máy thì dùng.
6. Test stub cho từng phần; chạy `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`.

Được cài thêm: `vietocr`, `pypdfium2` (và phụ thuộc pip tự kéo). Model vào `E:\LawVN-Lab\cache\huggingface`. Tối đa 2 vòng tự sửa mỗi phần; phần kẹt ghi BLOCKED, làm tiếp phần khác.

Báo cáo `.pi/runs/V2-REPORT.md`: thay đổi, bảng CER trước/sau, bảng recall EN, đỉnh RAM/CPU, lệnh + kết quả. Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
