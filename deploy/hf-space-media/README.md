---
title: LawVN Media
tags:
  - asr
  - ocr
sdk: docker
app_port: 7860
suggested_hardware: cpu-basic
---

# LawVN Media

API tiếng Việt cho demo LawVN, chạy Docker trên HF Spaces CPU Basic miễn phí. Một Uvicorn
worker, một lượt nhận tải/xử lý và tối đa một lượt chờ 3 giây (quá tải trả `429`). PhoWhisper
và VietOCR nạp theo yêu cầu đầu tiên rồi giữ trong RAM. Mỗi engine dùng 2 luồng CPU; OCR
chạy ONNX Runtime, không cần Torch. `/health` chỉ kiểm tra tiến trình, không đánh thức model.

| Endpoint | Đầu vào | Kết quả JSON |
|---|---|---|
| `GET /health` | Không cần khoá | `{"status":"ok"}` |
| `POST /asr` | WAV/WebM/OGG/MP3 ≤ 15.000.000 byte, ≤ 120 giây sau giải mã | `text`, `duration_seconds` |
| `POST /ocr` | PNG/JPG/WebP/TIF một khung hoặc PDF scan ≤ 10 trang; ≤ 10.000.000 byte, ≤ 12 MP mỗi ảnh/trang | `text`, `pages` |

Hai POST dùng `Authorization: Bearer <MEDIA_API_KEY>`, multipart trường `file`; tên tệp
phải có đúng đuôi. PDF được render 150 DPI và OCR từng trang. Không lưu lâu dài tệp tải lên.
Không gửi tài liệu nhạy cảm nếu chưa được phép xử lý tại HF.

## Model và cấu hình

- `MEDIA_API_KEY`: secret dùng chung với backend Vercel, không phải token HF.
- `ASR_MODEL_REPO`: ID repo model riêng tư, dạng `<namespace>/phowhisper-small-ct2`.
- `HF_TOKEN`: secret có quyền đọc repo CT2 riêng tư, chỉ đặt trên Space.
- `ASR_MODEL_DIR`: chỉ dùng khi chạy local; ưu tiên hơn `ASR_MODEL_REPO`.
  Bản int8 `E:\LawVN-Lab\models\phowhisper-small-ct2` được tạo bằng
  `scripts/demo/convert_phowhisper.ps1` (`vinai/PhoWhisper-small`, kèm tokenizer/preprocessor).
  Claude sẽ upload thư mục này vào repo model riêng tư, không nhúng model vào image/Space repo.
- OCR lấy PP-OCRv5 mobile và VietOCR ONNX theo revision cố định từ HF Hub công khai.

## Đo local (không Docker)

Python 3.12 trên Windows, FFmpeg local, một tiến trình phục vụ cả hai model. WAV dài 8,55 s;
ảnh render trang 1 của `data/samples/upload/noi-quy-lao-dong.pdf`. Các POST dưới đây HTTP 200.
Vòng đo này dùng cache model OCR đã có; model trong tiến trình vẫn nạp lười.

| Lượt đo | Thời gian HTTP | RSS đỉnh cây tiến trình |
|---|---:|---:|
| Mở tiến trình → `/health` | 0,89 s | 49,9 MiB tại lúc sẵn sàng |
| ASR đầu tiên | 3,27 s | 532,4 MiB |
| OCR đầu tiên | 10,44 s | 836,5 MiB |
| ASR đã nạp model | 2,53 s | 797,4 MiB |
| OCR đã nạp model | 9,61 s | 1002,5 MiB |

Vòng trước, khi có tải artifact OCR từ Hub, OCR đầu tiên mất 37,98 s. Ước tính cho hai tệp
mẫu: 1–2 GiB RAM để có dư địa; không phải ngưỡng xấu nhất. Chưa đo trên HF CPU Basic: thời gian
đánh thức Space, tải repo CT2 và PDF nhiều trang có thể dài hơn phép đo local.

Chạy `bench_local.py` từ monorepo với `ASR_MODEL_DIR`, `ffmpeg` trong PATH (hoặc
`FFMPEG_BINARY`) và cài thêm `httpx psutil`. Script dùng cổng loopback 7861, tạo khoá tạm
trong bộ nhớ và tự dừng server sau khi đo.
