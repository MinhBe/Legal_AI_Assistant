# Bàn giao: Soạn biểu mẫu Word từ file mẫu bất kỳ

Nhánh `demo/form-drafting`, tách từ `7f5f454` (`demo/interview-agentic`). Trạng thái: chạy được trên máy local, chưa push.

## Làm được gì

1. **Admin** tải lên một file mẫu bất kỳ (≤ 10 MB): `.docx`, `.doc` cũ, PDF có chữ, PDF scan, ảnh (`png/jpg/tif/webp`).
   Mọi nguồn được chuẩn hóa về `.docx`. Hệ thống dò chỗ cần điền (`……`, `___`, `[ ]`, tab dẫn chấm) trong đoạn văn, ô bảng, header và footer.
2. **Mô hình** (DAHL, GLM-5.3-Flash, dự phòng MiniMax-M2.7, không bao giờ DeepSeek) đặt tên, nhãn, kiểu (text/date/number/choice/checkbox/long_text), bắt buộc và gợi ý cho từng ô.
   Admin sửa rồi duyệt. Template được lưu theo phiên bản, kèm file gốc (`source.bin`).
3. **Luật sư** chọn template và mô tả tình huống. Agent LangGraph (`propose → review → render`) trích giá trị, dừng lại hỏi các trường bắt buộc còn thiếu và báo rõ từng ô nhập sai.
   Luật sư sửa và duyệt, rồi tải về `.docx` thật: giữ font, căn lề, in đậm, bảng, header/footer, ngày ghi dd/mm/yyyy.
4. **Trace** Langfuse (tag `variant=forms`) và JSON local `data/forms/trace/` không lưu giá trị thô của hồ sơ.

## Cấu trúc code

| Vùng | File |
| --- | --- |
| Nhận và chuyển định dạng | `backend/app/agentic_demo/forms/{content,convert,ocr,_ocr_layout,legacy,_word_worker}.py` |
| Dò chỗ trống, schema, render Word | `forms/{extract,schema}.py` |
| Thư viện template có phiên bản | `forms/library.py` → `data/forms/templates/<id>/` |
| Agent LangGraph điền và duyệt | `forms/workflow.py` |
| API `/api/demo/forms` | `forms/api.py`, gắn trong `agentic_demo/server.py` |
| Giao diện thử `/forms` | `agentic_demo/static/forms.html` (không dùng CDN, không dùng innerHTML với dữ liệu server) |
| LLM và dự phòng key/model | `agentic_demo/llm.py` |
| Test | `backend/tests/test_agentic_demo_{forms,form_conversion,llm_fallback}.py` |

## Chạy

```powershell
.venv\Scripts\python.exe -m pip install -r backend\requirements-forms.txt
$env:DEMO_LLM_KEYS_DIR='<thư mục key DAHL>'
$env:CLOUD_LLM_MODEL='zai-org/GLM-5.3-Flash'
$env:CLOUD_LLM_FALLBACK_MODELS='MiniMaxAI/MiniMax-M2.7'
$env:CLOUD_LLM_TIMEOUT='45'
powershell -ExecutionPolicy Bypass -File scripts\demo\start_forms_demo.ps1
```

Mở http://127.0.0.1:9100/forms. Vai được chọn bằng header `X-Demo-Role` (admin/lawyer), chỉ dùng trên loopback.
Header này **không phải xác thực**: khi đưa lên production phải gắn auth thật.

Test: `cd backend; ..\.venv\Scripts\python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py` (42 passed).

## Giới hạn đã biết

- DAHL gói miễn phí hay báo quá tải (429) hoặc hết giờ chờ. Code tự chuyển key/model; nếu nghẽn hết thì trả 503 kèm lời nhắc bấm lại.
- OCR (RapidOCR CPU) mất dấu tiếng Việt và không dựng lại lưới bảng trong ảnh. DAHL chưa có model vision. Admin phải soát kỹ mẫu tạo từ ảnh.
- `.doc` cũ: Word COM bị treo trên máy dev, nên chuyển qua antiword, chỉ giữ chữ. Nên lưu sang `.docx` trước khi tải lên.
- PDF được chuyển bằng pdf2docx. Bố cục phức tạp có thể lệch, nên ưu tiên `.docx` gốc.
- Checkpoint của phiên điền nằm trong RAM: khởi động lại server sẽ mất các phiên đang dở. Production nên dùng checkpointer bền (Postgres/SQLite).
- PyMuPDF (kéo theo pdf2docx) dùng giấy phép AGPL: cần xem lại trước khi dùng thương mại.

## Lịch sử commit

`2cec00a` dự phòng key/model DAHL · `5b5c60b` tính năng forms (F2 + F2B) · `943102f` báo lỗi theo từng ô · `82cce3a` lưu file gốc · commit này: tài liệu bàn giao.
