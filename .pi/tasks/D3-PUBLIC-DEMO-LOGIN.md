# D3 — Vào demo không mật khẩu (chọn vai), an toàn cho site public (Pi dev)

Đọc `.pi/runs/D2-REPORT.md` trước. Repo `lawvn-integrated`, nhánh `demo/interview-agentic`. Được: sửa code + commit (theo `.gitmessage`, dòng cuối `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`); `vercel deploy --prod` cho `lawvn-api`; `vercel deploy` preview cho `lawvn-app`; `vercel curl/inspect/logs`. CẤM: `vercel alias`, promote web, `vercel env add/rm` (nếu cần biến mới, code mặc định an toàn và ghi tên biến vào báo cáo để Claude đặt), push git, in/ghi secret, đọc `.env*`. KHÔNG đọc skill ngoài repo (Claude miễn).

Minh muốn người xem demo vào thẳng không cần mật khẩu.

## Phải sửa trước (từ D2)
- Login qua Origin hợp lệ trả **503** "Dịch vụ demo tạm thời không khả dụng" → đọc `vercel logs`/`vercel inspect --logs` của deployment API production để tìm lỗi thật (kết nối Neon: sslmode/channel_binding, driver psycopg binary trên Linux, search_path schema `agentic_demo`, NullPool, timeout cold start…), sửa code (không đổi env). Log ra đủ loại lỗi (tên exception) nhưng không lộ chuỗi kết nối.
- Origin `https://tuvanluat.vercel.app` bị 403 dù có trong `LAWVN_ALLOWED_ORIGINS` (prod, CSV: tuvanluat, lawvn-app-eng17, lawvn-api) trong khi `https://lawvn-api.vercel.app` qua → tìm vì sao (thêm endpoint `/api/cloud/status` cho vai dev hoặc log debug tạm in **danh sách origin đã parse** — origin không phải secret), sửa.

## Việc
1. Khi `LAWVN_PUBLIC_DEMO=true` (mặc định false): trang login V5.5 cloud có 4 nút vai (Người dùng=customer, Luật sư=lawyer, Admin=admin, Developer=dev). `POST /api/auth/demo {role}` (kiểm Origin như login) cấp cookie phiên ký HttpOnly/Secure/SameSite=Lax cho tài khoản demo của vai đó, mỗi phiên có id riêng (để cô lập dữ liệu người xem). Giữ login mật khẩu song song.
2. Chống lạm dụng khi public demo bật: **KHÔNG giới hạn số câu chat** (Minh chấp nhận chi phí token; nếu code P1 đã có quota chat thì tắt khi `LAWVN_PUBLIC_DEMO=true`); upload biểu mẫu ≤ 10 MB, ≤ 20 mẫu/ngày toàn hệ thống, chỉ admin demo; admin demo không xoá được template gốc/đã seed (chỉ ẩn bản của chính phiên); dữ liệu người xem tạo (template, lượt điền, feedback) gắn `demo_session` và có job dọn > 24 giờ (endpoint `/api/cron/cleanup` bảo vệ bằng `CRON_SECRET` + `vercel.json` crons nếu gói cho phép; nếu không thì dọn lười khi có request). Không vai nào xem cấu hình/khoá/log thô.
3. UI: dải thông báo "Bản demo công khai — dữ liệu tự xoá sau 24 giờ, không nhập thông tin thật".
4. Test (stub DB): demo login từng vai, tắt cờ → 404/403, chat không bị 429 khi public demo bật, cô lập phiên, admin không xoá được template seed, cleanup.
5. Deploy API prod + web preview, smoke: 4 nút vào được (dùng `vercel curl`/HTTP thật vì không cần mật khẩu), chat câu thử việc → Điều 25 (DAHL hoặc Unicorn nếu `runtime_config` có endpoint), upload `data/form-samples/mau-don-xin-nghi-viec-so-1.docx` bằng vai admin → >4 trường, rồi xoá dữ liệu test của phiên.

Báo cáo `.pi/runs/D3-REPORT.md` (URL web preview cuối, kết quả smoke, biến môi trường Claude cần đặt). Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`. Tối đa 4 vòng deploy-sửa.
