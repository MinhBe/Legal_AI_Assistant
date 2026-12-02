# V5.5 online — bàn giao cho Claude/Minh

**Chỉ dùng cho demo công khai.** Không nhập hồ sơ thật, PII, tài liệu nội bộ hoặc dữ liệu điều tra. Chỉ người được Minh phê duyệt thực hiện các bước có thay đổi trên dịch vụ thật. Kết quả D1 Preview ghi ở `.pi/runs/D1-REPORT.md`.

## Thiết kế và giới hạn

- `lawvn-app` giữ giao diện static V5.5 và `/api/*` cùng origin. Cookie host-only không cần CORS; `/graph` chuyển tới đồ thị public hiện có. Cloud adapter thay luồng chọn danh tính bằng đăng nhập; bản local không tải adapter này.
- **Deploy cây staging, không deploy trực tiếp checkout.** Cả `lawvn-api` và `lawvn-app` có Root Directory `.`. API staging dùng cấu hình `fastapi` và entry ASGI `deploy/api-v55/index.py` được chép ra `index.py` ở gốc. Vercel chuyển `/health` và `/api/*` vào ASGI với path gốc; không cần rewrite từng đường dẫn trong project API. Staging đưa `backend/requirements-vercel.txt` thành `requirements.txt` và chỉ mang file được liệt kê. Cách này không đổi manifest hay entry mặc định của local/legacy.
- Một lượt chat trả JSON thay SSE để không phụ thuộc buffering của rewrite. Không checkpoint hội thoại; hỏi đủ ngữ cảnh từng lượt. Chat dùng E5 int8/pgvector + BM25 trong Function + RRF như V7, lọc hiệu lực bằng code và kiểm ID trích dẫn. Không coi kết quả staging là căn cứ pháp lý đã duyệt.
- Function x86-64, Python 3.12, ONNX Runtime CPU. Model/tokenizer gzip nằm trong bundle, đọc vào RAM, không tải model từ mạng. Staging lấy phần inference từ wheel CPU Linux chính thức, giữ license/notice; không mang bộ quantization/dev vào Function. Không đổi phiên bản runtime/wheel hoặc requirements mà chưa đo lại bundle và recall.
- Unicode tiếng Việt qua Web Speech API nếu trình duyệt hỗ trợ, có thể dùng dịch vụ nhận dạng của nhà cung cấp trình duyệt. Từ chối quyền hoặc không hỗ trợ thì nhập tay. Không đưa audio lên API LawVN. Không có PhoWhisper, OCR ảnh/PDF scan, workforce/Ollama, hồ sơ/cộng tác local, các màn chi tiết Langfuse local hoặc xử lý nền.
- Admin tải lên và duyệt DOCX hoặc PDF có chữ (tối đa 2 MiB; PDF 1–10 trang). PDF dựng lại theo lớp chữ, không bảo toàn bố cục. Luật sư chỉ thấy mẫu đã duyệt, điền và tải DOCX. Dữ liệu điền không lưu ở Neon. Khách/dev không có quyền sửa mẫu; cả bốn vai trò được chat và gửi đánh giá.

## Biến môi trường (chỉ tên)

| Nơi | Biến |
| --- | --- |
| API Vercel | `LAWVN_RUNTIME` (cloud), `NEON_DATABASE_URL`, `LAWVN_SESSION_SECRET`, `LAWVN_ALLOWED_ORIGINS`, `LAWVN_UNICORN_KEY`, `DAHL_TOKENS` |
| Tiến trình nạp hoặc seed (không đặt lên Vercel) | `NEON_DATABASE_URL` với quyền DDL/nạp, `LAWVN_DEMO_ADMIN_PASSWORD`, `LAWVN_DEMO_LAWYER_PASSWORD`, `LAWVN_DEMO_CUSTOMER_PASSWORD`, `LAWVN_DEMO_DEV_PASSWORD` |
| Tiến trình cập nhật tunnel (không đặt trên web) | `NEON_DATABASE_URL` với quyền ghi `runtime_config`; `LAWVN_UNICORN_KEY` được script local sử dụng khi xác minh fingerprint |
| Smoke local HTTP duy nhất | `LAWVN_CLOUD_LOCAL_HTTP` (1); **không đặt trên Vercel** |

`LAWVN_SESSION_SECRET` ngẫu nhiên tối thiểu 32 byte. `LAWVN_ALLOWED_ORIGINS` là danh sách phân tách bằng dấu phẩy, đúng origin HTTPS (không slash cuối), gồm alias preview đã chọn và `https://tuvanluat.vercel.app` khi định phát hành. `DAHL_TOKENS` phân tách bằng dấu phẩy hoặc xuống dòng; chỉ gọi `inference.dahl.global`, kể cả chọn DeepSeek. Unicorn dùng URL lưu ở bảng Neon, cache tối đa 30 giây mỗi Function; 429/lỗi tuyến chuyển GLM rồi MiniMax. Danh mục báo **đã cấu hình**, không bảo đảm provider đang online.

## Trình tự vận hành

1. **Lấy mốc rollback.** Ghi URL deployment hiện phục vụ `tuvanluat.vercel.app`, trạng thái `/graph` và cấu hình redirect. Xác nhận account `minhbe`, scope `eng17`, Root Directory `.` cho cả hai dự án; API staging khai báo preset `fastapi` trong `vercel.json`. Không đổi alias API cũ để không làm web legacy gọi nhầm route.
2. **Chuẩn bị Neon.** Chọn branch/database demo riêng. Dùng kết nối direct với TLS và bật `vector` (`CREATE EXTENSION IF NOT EXISTS vector;`) bằng role quản trị Neon. Chỉ nạp `chunks.jsonl` V7 đã kiểm duyệt, không restore dump từ lab. Gán `NEON_DATABASE_URL` cho loader/seed bằng cơ chế bí mật của người vận hành. Chạy từ repo:

   ```powershell
   .venv/Scripts/python.exe -m pip install -r backend/requirements-vercel.txt onnxruntime onnx
   .venv/Scripts/python.exe scripts/deploy/export_e5_int8.py
   .venv/Scripts/python.exe scripts/deploy/load_neon_v7.py --load --eval
   .venv/Scripts/python.exe scripts/deploy/seed_v55_cloud.py
   .venv/Scripts/python.exe scripts/deploy/stage_v55_api.py .pi/p1-api-release
   ```

   Seed tạo các tài khoản `admin`, `lawyer`, `customer`, `dev`, mật khẩu khác nhau (16–256 ký tự) và hash scrypt. Chỉ chia sẻ mật khẩu nội bộ bằng kênh được duyệt. Giữ role Function có quyền `USAGE` schema, `SELECT` chunks/manifest/accounts/runtime_config, quyền `SELECT/INSERT/UPDATE/DELETE` quota, `SELECT/INSERT/UPDATE` mẫu, `INSERT/UPDATE/SELECT` phản hồi; **không** cấp DDL, quyền ghi tài khoản, corpus hay runtime_config. Dùng URL role Function cho Vercel. Không đưa URL hoặc password vào câu lệnh/log. Tài khoản updater chỉ cần `USAGE` và `SELECT/INSERT/UPDATE` runtime_config. Chạy `scripts/demo/use_unicorn.ps1 -Line <dòng LAWVN_ENDPOINT từ log>` với role updater để ghi URL đã kiểm fingerprint. Chạy lại sau khi tunnel đổi.
3. **Đo và cài env cho preview.** Dùng Linux x86-64/Python 3.12 (ví dụ container Python 3.12 với staging mount chỉ đọc); chạy `python -m pip install --no-compile --target /tmp/p1-pkg -r /stage/requirements.txt` rồi `du -sb /stage /tmp/p1-pkg`. Tổng < 240.000.000 byte trước khi mở preview. Kiểm tra thêm giới hạn bundle thực tế trong build Vercel; ước tính không bao gồm shim của Vercel. Nếu vượt thì dừng.

   ```powershell
   vercel link --cwd .pi/p1-api-release --project lawvn-api --scope eng17
   vercel env add LAWVN_RUNTIME preview --cwd .pi/p1-api-release --scope eng17
   vercel env add NEON_DATABASE_URL preview --cwd .pi/p1-api-release --scope eng17
   vercel env add LAWVN_SESSION_SECRET preview --cwd .pi/p1-api-release --scope eng17
   vercel env add LAWVN_ALLOWED_ORIGINS preview --cwd .pi/p1-api-release --scope eng17
   vercel env add LAWVN_UNICORN_KEY preview --cwd .pi/p1-api-release --scope eng17
   vercel env add DAHL_TOKENS preview --cwd .pi/p1-api-release --scope eng17
   ```

   Nếu biến đã tồn tại, người vận hành kiểm tra scope trước khi cập nhật; không dùng `env pull`. Dùng tên alias web preview đã được Minh duyệt và đưa origin đó vào allowlist **trước** khi deploy API. Đảm bảo thiết lập Deployment Protection cho phép rewrite web → API preview bằng cơ chế đã phê duyệt; không tắt bảo vệ toàn dự án hoặc đặt bypass secret trong static config. Nếu preview không thể phục vụ đường rewrite công khai, dừng ở preview và thống nhất cấu hình/promotion có mục tiêu với Minh.
4. **Deploy preview API rồi web, không `--prod` trong bước này.** Dùng URL bất biến của API vừa deploy để tạo web staging; không đổi alias `lawvn-api.vercel.app` đang dùng cho phiên bản khác. URL preview không chứa secret.

   ```powershell
   vercel deploy --cwd .pi/p1-api-release --scope eng17 --archive=tgz
   .venv/Scripts/python.exe scripts/deploy/stage_v55_web.py .pi/p1-web-release --api-origin <HTTPS_API_PREVIEW>
   vercel link --cwd .pi/p1-web-release --project lawvn-app --scope eng17
   vercel deploy --cwd .pi/p1-web-release --scope eng17
   ```

5. **Smoke qua URL preview bất biến (hoặc alias preview đã được duyệt riêng).** Kiểm `/api/cloud/status` và browser giữ cookie `Secure`, `HttpOnly`, `SameSite=Lax` qua rewrite; `X-LawVN-Demo-Account` đơn lẻ không được đăng nhập. Đăng nhập từng vai trò. Chat từ khách với câu nghỉ hằng năm phải có dẫn chiếu mở được, mốc tra cứu và model thực dùng. Thử Unicorn online rồi offline → GLM, thử GLM 429 → MiniMax trên cơ chế thử đã duyệt (không cưỡng bức phát nhiều lượt). Xác minh giới hạn chat theo hai tài khoản và hai IP thật, `429`/`Retry-After`, đặc biệt `x-vercel-forwarded-for` qua static rewrite. Gửi phản hồi; admin tải DOCX/PDF có chữ → duyệt, luật sư tải Word hoàn chỉnh; khách/dev bị 403; scan/ảnh/tệp quá cỡ bị từ chối. Kiểm mic `vi-VN` (gồm nhập tay khi không có quyền), sign-out, `/graph`, cold-start/độ trễ và bundle. Nếu rewrite, cookie, quota, truy hồi hoặc auth không đạt thì **không đổi alias chính**.
6. **Phát hành và rollback (cần Minh duyệt).** Bảo đảm cả hai deployment bất biến sẽ còn được giữ, API rewrite có thể phục vụ domain chính và allowlist đã gồm domain chính. Chỉ chuyển alias UI sau khi tất cả smoke pass:

   ```powershell
   vercel alias set <WEB_PREVIEW_URL_DA_KIEM> tuvanluat.vercel.app --scope eng17
   # Nếu có lỗi: trỏ alias về deployment UI cũ đã ghi ở bước 1.
   vercel alias set <WEB_DEPLOYMENT_CU> tuvanluat.vercel.app --scope eng17
   ```

   Sau khi chuyển alias, chạy lại smoke rút gọn trên domain chính. Không xóa deployment/branch cũ; không cần rollback dữ liệu V7 nếu chỉ trỏ UI về bản trước. Nếu staging và API public preview không khả dụng lâu dài theo chính sách team, cần giải pháp alias API riêng được duyệt trước khi phát hành.
