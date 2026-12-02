# D2 — API production lawvn-api + web preview nối được, sửa Origin/login (Pi dev)

Đọc `.pi/runs/D1-REPORT.md` trước. Repo `lawvn-integrated`, nhánh `demo/interview-agentic`. Được: sửa code + commit (theo `.gitmessage`, dòng cuối `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`); `vercel deploy --prod` **chỉ cho project `lawvn-api`** (Minh đã duyệt thay API cũ; rollback: `https://lawvn-kv302d4oj-eng17.vercel.app`); `vercel deploy` preview cho `lawvn-app`; `vercel curl/inspect/logs`. CẤM: `vercel alias`, `vercel promote` web, `vercel env add/rm`, push git, in/ghi secret, đọc `.env*`. KHÔNG đọc skill ngoài repo (Claude miễn).

Env production của `lawvn-api` đã đặt: `LAWVN_RUNTIME, NEON_DATABASE_URL, LAWVN_SESSION_SECRET, LAWVN_ALLOWED_ORIGINS(=https://tuvanluat.vercel.app,https://lawvn-app-eng17.vercel.app,https://lawvn-api.vercel.app), LAWVN_UNICORN_KEY, DAHL_TOKENS`.

## Việc
1. Tìm vì sao mọi Origin (kể cả `https://tuvanluat.vercel.app`) bị 403 ở D1: kiểm logic so Origin/Host khi request đi qua rewrite của web (Host là API, Origin là web), cách đọc `LAWVN_ALLOWED_ORIGINS`, và cho phép origin preview của `lawvn-app` dạng `https://lawvn-*-eng17.vercel.app` (khớp mẫu chặt, chỉ team eng17) để kiểm trước khi gắn domain. Viết test, sửa.
2. Deploy `lawvn-api` **production** (`.pi/p1-api-release`, stage lại nếu code đổi) → `https://lawvn-api.vercel.app` (không bị Deployment Protection). Smoke: `/health` 200, `/api/models` 401 không cookie, POST login với Origin hợp lệ + mật khẩu sai → 401 (không phải 403), Origin lạ → 403.
3. Web: `stage_v55_web.py .pi/p1-web-release --api-origin https://lawvn-api.vercel.app`, deploy preview `lawvn-app`; kiểm qua rewrite từ origin web: `/api/auth/me` 401 JSON (không còn 302 SSO), login sai mật khẩu 401. Ghi URL web preview.
4. Không thử đăng nhập đúng (mật khẩu chỉ Minh giữ) — ghi bước để Minh tự kiểm: đăng nhập 4 vai, chat câu thử việc → Điều 25, upload mẫu .docx, mic Web Speech.

Báo cáo `.pi/runs/D2-REPORT.md` (URL, kết quả, lệnh alias + rollback cho Claude). Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`. Tối đa 4 vòng deploy-sửa.
