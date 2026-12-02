# D1 — Deploy PREVIEW bản V5.5 cloud lên Vercel và sửa đến khi smoke test đạt (Pi dev)

Repo `lawvn-integrated`, nhánh `demo/interview-agentic`. Được: sửa code + commit (theo `.gitmessage`, dòng cuối `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`), chạy `vercel deploy` **chỉ preview** (`--scope eng17`), `vercel curl`, `vercel inspect`, `vercel logs`. CẤM: `vercel deploy --prod`, `vercel alias`, `vercel promote`, `vercel env add/rm` (env đã đặt sẵn), git push, in hay ghi secret, đọc `.env*`/`.vercel/.env*`. KHÔNG đọc skill ngoài repo (Claude miễn).

## Đã có
- Runbook `docs/deploy/vercel-v55.md`, script `scripts/deploy/stage_v55_api.py`, `stage_v55_web.py`, báo cáo `.pi/runs/P1-REPORT.md`.
- Neon nhánh `v55-cloud` đã nạp V7 (2.223 đoạn, MRR@10 0,565, 0 đoạn hết hiệu lực top-5) và seed 4 tài khoản `admin, lawyer, customer, dev` (mật khẩu chỉ ở file local của Claude — KHÔNG đọc file `data/demo/deploy/demo-accounts.txt`; để thử đăng nhập, dùng test tự tạo hoặc kiểm 401/redirect).
- Project `lawvn-api` (eng17): env **preview** đã có `LAWVN_RUNTIME, NEON_DATABASE_URL, LAWVN_SESSION_SECRET, LAWVN_ALLOWED_ORIGINS(=https://tuvanluat.vercel.app), LAWVN_UNICORN_KEY, DAHL_TOKENS`. Thư mục release đã link: `.pi/p1-api-release` (tạo lại bằng stage script nếu cần, giữ `.vercel/project.json`).
- Preview API gần nhất `https://lawvn-fcctpi0c7-eng17.vercel.app`: `/health` trả NOT_FOUND (route/rewrite hoặc entry chưa đúng).

## Việc
1. Sửa cho API preview chạy: entry ASGI đúng, rewrite `/api/*` và `/health`, bundle < 250 MB (đo trên artifact thật bằng `vercel inspect`/logs), cold start chấp nhận được. Preview có Deployment Protection → dùng `vercel curl <url><path>`.
2. Smoke API: `/health` 200; `/api/models` không cookie → 401; trang login; Origin lạ → 403; (nếu có test login dùng tài khoản tạm do bạn seed vào bảng với mật khẩu ngẫu nhiên rồi XOÁ sau test — ghi rõ) chat RAG trả trích dẫn Điều 25 cho câu thử việc; fallback model khi Unicorn chưa có endpoint; forms upload .docx mẫu `data/form-samples/mau-don-xin-nghi-viec-so-1.docx` → >4 trường.
3. Web: `stage_v55_web.py .pi/p1-web-release --api-origin <API_PREVIEW>` → link `lawvn-app` → deploy preview → smoke UI (trang tải, đăng nhập hiển thị, gọi API qua rewrite, mic dùng Web Speech khi không có `/api/voice`). Giữ `/graph` nếu bản production cũ có (kiểm `tuvanluat.vercel.app/graph` hiện tại trả gì, chỉ đọc).
4. Ghi URL preview cuối (API + web) và kết quả từng bước vào `.pi/runs/D1-REPORT.md`, kèm lệnh promote/alias mà Claude sẽ chạy và lệnh rollback (deployment production hiện tại của `tuvanluat.vercel.app`, chỉ đọc bằng `vercel inspect tuvanluat.vercel.app`).

Tối đa 4 vòng deploy-sửa. Dòng cuối báo cáo `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
