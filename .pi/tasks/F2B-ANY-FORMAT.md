# F2B — Biểu mẫu nhận mọi định dạng, luôn xuất Word thật (Pi dev)

Tiếp nối F2 (đọc `.pi/runs/F2-REPORT.md`, đã DONE). Cùng worktree `E:\LawVN-Lab\source\lawvn-forms`, nhánh `demo/form-drafting`. KHÔNG commit/push, không sửa `backend/app/legal_b/*`, không đụng repo khác. Python `.venv/Scripts/python.exe`. LLM chỉ DAHL (`DEMO_LLM_KEYS_DIR`, `CLOUD_LLM_MODEL=zai-org/GLM-5.3-Flash`); KHÔNG DeepSeek. Test dùng LLM/OCR giả. RAM máy đang ~80%: không chạy song song nhiều tiến trình nặng, tắt tiến trình con sau khi dùng.

## Yêu cầu của Minh
"Đưa dạng văn bản gì cũng làm được": admin tải `.docx`, `.doc` cũ, PDF có chữ, PDF scan, ảnh (`.png/.jpg/.jpeg/.tif/.tiff/.webp`) → đều ra template `.docx` thật (giữ bố cục/bảng tốt nhất có thể) → đi tiếp luồng F2 hiện có (schema, duyệt, luật sư điền, xuất Word). Mẫu thật: `data/form-samples/mau-don-xin-nghi-viec-so-1.docx` và `.pdf` (cùng nội dung), `data/form-samples/van_thumau-don-xin-nghi-phep-...doc`.

## Thiết kế (module `forms/convert.py` hoặc tách nhỏ, mỗi file < 250 dòng)
Mọi đầu vào được **chuẩn hóa thành .docx** trước, rồi dùng lại `extract.py` y nguyên.
1. **PDF có lớp chữ**: `pip install pdf2docx` (kéo PyMuPDF) → chuyển PDF→DOCX giữ bảng/đoạn/căn lề. Sau chuyển, dọn rác thường gặp (text box/khung định vị tuyệt đối nếu làm hỏng việc dò chỗ trống; dòng chấm bị tách run). Fallback: cách dựng từ lớp chữ hiện có của F2.
2. **PDF scan / ảnh**: OCR có thể thay engine (`DEMO_FORMS_OCR=...`). Mặc định thử theo thứ tự: (a) mô hình thị giác qua DAHL nếu cổng DAHL có model vision (tự dò danh sách model bằng client có sẵn, KHÔNG in key; nếu không có thì bỏ), yêu cầu trả cấu trúc đoạn/bảng dạng JSON; (b) `pip install rapidocr_onnxruntime` chạy CPU. Ghi rõ trong báo cáo engine nào nhận dấu tiếng Việt tốt hơn trên ảnh render từ PDF mẫu (render trang PDF bằng PyMuPDF ở 200 dpi để làm ảnh thử). Dựng .docx từ kết quả OCR (đoạn + bảng), font Times New Roman 13, đánh dấu chỗ trống bằng chuỗi `……` để extract nhận.
3. **.doc cũ**: chuyển .doc→.docx bằng Word COM trong **tiến trình con riêng có timeout cứng 60 giây**, `Visible=False`, `DisplayAlerts=0`, mở read-only, quá hạn thì chỉ kill đúng PID WINWORD do chính mình tạo (không kill Word của Minh). Fallback: `antiword` (có ở `C:\Program Files\Git\mingw64\bin\antiword.exe`) → dựng .docx từ chữ. Báo cáo ghi rõ đường nào đã chạy được.
4. Nhận diện định dạng bằng chữ ký nội dung (giữ cơ chế F2), giới hạn 10 MiB, PDF tối đa 10 trang; lỗi trả thông báo tiếng Việt rõ ràng. API/UI: thêm phản hồi `source_format` + `conversion` (engine, cảnh báo như "OCR, cần admin kiểm kỹ") và hiển thị cảnh báo trên tab Admin; `accept` của input file mở rộng.

## Kiểm chứng
- Test (OCR/LLM giả, không gọi mạng): PDF→docx có bảng giữ được bảng; ảnh → docx có đoạn + chỗ trống; .doc qua fallback antiword (giả lập COM lỗi/timeout); định dạng giả bị 415; PDF > 10 trang bị từ chối.
- Chạy thật với DAHL: trích trường từ `mau-don-xin-nghi-viec-so-1.docx` và từ `.pdf`, và từ 1 ảnh PNG render từ trang 1 của PDF. Lập bảng so sánh danh sách trường (tên/nhãn/kiểu/bắt buộc) giữa 3 nguồn, nêu trường lệch. Điền thử 1 lượt từ template PDF và xuất `.docx`, mở lại bằng python-docx, không còn placeholder. Thử file `.doc` nghỉ phép.
- `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py` xanh.
- Không tự khởi động lại server 9100 (Claude sẽ khởi động từ shell của Claude). Nếu cần server để thử, dùng cổng 9101 rồi tắt khi xong.

Docstring tiếng Việt ngắn nói vì sao. Tối đa 2 vòng tự sửa mỗi phần; phần kẹt ghi BLOCKED.
Báo cáo `.pi/runs/F2B-REPORT.md` (file, gói đã cài, lệnh + kết quả, bảng so trường, engine OCR chọn và lý do, giới hạn còn lại). Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
