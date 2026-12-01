# F2 — Biểu mẫu: admin tải file mẫu → trích trường → luật sư điền → xuất Word thật (Pi dev)

Worktree `E:\LawVN-Lab\source\lawvn-forms`, nhánh `demo/form-drafting` (từ 7f5f454). KHÔNG commit/push. KHÔNG đụng `lawvn-integrated` hay `lawvn-voice`. Python `.venv/Scripts/python.exe` (đã nối gói bản chính; pip install vào đây). Không sửa `backend/app/legal_b/*` (chỉ import đọc).
Nền: `backend/app/agentic_demo/` (graph `draft` LangGraph có tool + interrupt duyệt, LangChain, Langfuse, server.py local với header `X-Demo-Role`), `backend/app/docgen/service.py` (placeholders), `backend/app/templates_lib/service.py`, `backend/app/legal_b/local_skill_document.py`. LLM: DAHL (biến `DEMO_LLM_KEYS_DIR`, `CLOUD_LLM_MODEL=zai-org/GLM-5.3-Flash` đã có trong môi trường khi Claude chạy server; trong test dùng LLM giả). Không gọi DeepSeek trực tiếp.

## Luồng nghiệp vụ
1. **Admin tải lên** một file bất kỳ: `.docx` (ưu tiên), `.pdf` có chữ, ảnh scan (tái dùng OCR nếu có, không bắt buộc). Ví dụ Minh sẽ đưa "đơn xin việc mẫu"; file mẫu đặt ở `data/form-samples/` (nếu thư mục trống, tự tạo 2 mẫu bằng python-docx: đơn xin việc và hợp đồng lao động ngắn, có bảng, chỗ trống dạng `……`, `___`, `[ ]`, `Họ và tên: ......`).
2. **Trích xuất thành template** (`backend/app/agentic_demo/forms/extract.py`): phát hiện chỗ cần điền trong đoạn văn VÀ ô bảng, giữ nguyên định dạng gốc (font, in đậm, bảng, header/footer). LLM đặt tên trường (snake_case tiếng Việt không dấu), nhãn hiển thị, kiểu (text/date/number/choice/checkbox/long_text), bắt buộc hay không, gợi ý; kết quả là schema JSON + file `.docx` template có placeholder (docxtpl/Jinja hoặc cơ chế placeholder của `docgen`). Admin xem lại/sửa schema rồi **duyệt** (lưu vào thư viện template — file JSON/thư mục trong `data/forms/`, có version).
3. **Luật sư dùng agent**: chọn template + mô tả tình huống bằng lời ("Nguyễn Văn A xin vị trí kế toán…") → node LangGraph trích giá trị từ mô tả, hỏi lại trường bắt buộc còn thiếu (interrupt), luật sư sửa form → render `.docx` thật (định dạng giữ nguyên, không còn placeholder) + bản xem trước HTML an toàn. Ghi trace Langfuse (không lưu PII thô: che giá trị trong trace).
4. **API** (router riêng `/api/demo/forms`): `POST /templates` (admin, multipart, kiểm MIME bằng nội dung, ≤ 10 MB), `GET /templates`, `GET/PUT /templates/{id}` (admin duyệt schema), `POST /fill` (lawyer: template_id + mô tả → form đề xuất + thread_id), `POST /fill/{thread_id}` (lawyer gửi form đã sửa / duyệt), `GET /documents/{id}.docx` (lawyer tải Word). Phân quyền đúng vai.
5. **Trang thử tối giản** `backend/app/agentic_demo/static/forms.html` tại `/forms` (không CDN, không innerHTML với dữ liệu server): tab Admin (tải file, xem schema, sửa, duyệt) và tab Luật sư (chọn template, mô tả, form sinh tự động, xem trước, tải .docx).
6. **Bản chạy riêng cổng 9100**: `scripts/demo/start_forms_demo.ps1` (QDRANT_URL server chung, Langfuse chung tag `variant=forms`, LLM DAHL mặc định như `start_demo.ps1`).

## Kiểm chứng
- Test (LLM giả): phát hiện chỗ trống ở đoạn văn + bảng, giữ định dạng (so run/bold/bảng trước-sau), schema hợp lệ, điền đủ → docx không còn placeholder và mở lại được bằng python-docx, thiếu trường bắt buộc → interrupt, MIME giả bị từ chối, phân quyền 403.
- Chạy thật 1 lượt với LLM DAHL trên mẫu đơn xin việc: lưu `data/forms/out/*.docx`, chụp trang `/forms` 2 tab bằng Chrome CDP (`data/demo/screens/forms-*.png`, deviceScaleFactor 2), chuyển 1 trang docx sang PNG nếu có công cụ sẵn (không cài LibreOffice; bỏ qua nếu không có).
- `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`.

Được cài: `docxtpl` (nếu dùng), `python-docx` (đã có). File < 250 dòng, docstring tiếng Việt ngắn nói vì sao. Tối đa 2 vòng tự sửa mỗi phần; phần kẹt ghi BLOCKED.

Báo cáo `.pi/runs/F2-REPORT.md` (file, lệnh + kết quả, ảnh, cách mở 9100, cách Minh thêm mẫu của mình). Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
