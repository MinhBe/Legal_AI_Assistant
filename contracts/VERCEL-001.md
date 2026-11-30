# VERCEL-001 — Tách import và lifespan của API demo

> **Mức duyệt giai đoạn demo (Minh 23/11: miễn dùng được):** Reviewer chỉ trả CHANGES/REJECT khi: lệch hình ảnh hoặc hành vi so với bản chuẩn, chức năng hỏng, typecheck/build lỗi, hoặc chạm file ngoài phạm vi. Lỗi nhỏ về a11y (focus, Escape, aria-label), icon phụ, tinh chỉnh không làm hỏng việc dùng: ghi dưới mục "Ghi chú để sau" và vẫn trả READY.

- **Cỡ:** /sm · **Vai:** Dev (`pi-role dev`) · **Nhánh:** `demo/vercel-backend`
- **Trần:** 35 request, 24.000 token đầu vào không cache, 35 phút. Chạm trần thì dừng và nộp phần đã có.

## Mục tiêu
Làm bước 1 của `docs/vercel-deploy-plan.md` §6: với `VERCEL_DEMO=true`, import và khởi động FastAPI không cần OCR, ML, crawler hay tác vụ nền; đường chạy local vẫn giữ nguyên.

## Phạm vi
- File được sửa (5): `backend/app/main.py`, `backend/app/config.py`, `backend/app/api/routes.py`, `backend/app/intel/precedents.py`, `backend/app/rag/text.py`.
- File cần đọc (dùng `rg -n` theo symbol, chỉ đọc vùng liên quan của file >300 dòng): kế hoạch §1, §6.1; năm file trên; `backend/app/intel/scheduler.py` (`TZ`, `start`, `stop`); `backend/app/intel/fulltext.py` và `backend/app/intel/inbox.py` (import); `backend/tests/test_intel.py`, `backend/tests/test_intel_v2.py`, `backend/tests/test_bm25.py` (chọn test hồi quy).
- Thêm setting `vercel_demo: bool = False`. Lifespan demo chỉ `yield` rồi thoát, trước DDL, `SessionLocal`, seed, warm-up và import/start/stop scheduler. Không bỏ các bước local; giữ điều kiện `INTEL_ENABLED`.
- Trong routes, chuyển import analyze/inbox/scheduler vào các handler cần chúng, sau kiểm tra chế độ local; các handler quét, status scheduler/inbox, phân tích và crawl trả 501 `Chưa hỗ trợ trên bản online` thay vì nạp stack đó. Đây chưa phải allowlist toàn API. Giữ các route đọc snapshot; digest dùng giờ `Asia/Ho_Chi_Minh` trực tiếp qua `ZoneInfo` thay vì `scheduler.TZ`.
- Giữ API đọc án lệ; chỉ import `upload_service` trong `fetch_texts`, dùng `TYPE_CHECKING` nếu `Fetcher` chỉ dùng làm annotation. Với `rag/text.py`, tách theo âm tiết trong demo, không thử import `underthesea`; local vẫn ưu tiên `underthesea` nếu có và giữ fallback cũ. Không đổi thuật toán hashing hay dữ liệu vector.

## Oracle (Reviewer tự chạy)
1. Kiểm `git diff --name-only <base>..HEAD` của riêng Dev: chỉ năm file trên (không tính `.pi/`, `contracts/`, `docs/design/chi-phi.csv`).
2. Trong môi trường Python backend: `python -m compileall -q app` và `python -m pytest -q -m 'not db and not llm' tests/test_intel.py tests/test_intel_v2.py tests/test_bm25.py`. Dùng DB test cô lập nếu fixture cần DB; không gọi crawler hay model thật.
3. Nếu nộp dẫn chứng `file:dòng`, từ gốc repo chạy `python -X utf8 .pi/bin/check-citations.py <file> --repo .` trước commit; phải báo 0 lỗi.
4. Chạy smoke Python từ thư mục tạm sạch, thêm `backend/` qua `PYTHONPATH`, đặt `VERCEL_DEMO=true`, `INTEL_ENABLED=true`, URL Postgres giả trỏ cổng local không có DB. Chặn và ghi nhận import bằng `sys.meta_path` ngay trước `from app.main import app`; assert không có lần thử import `app.intel.scheduler`, `app.intel.inbox`, `app.intel.analyze`, `app.intel.fetch`, `app.upload.service`, `app.upload.extract`, `pypdfium2`, `PIL`, `underthesea`, `sentence_transformers`, `torch`, `playwright` hoặc `faster_whisper` (so cả module con). Chạy `asyncio.run` với `async with app.router.lifespan_context(app)` và mock fail-on-call cho `engine.begin`, `Base.metadata.create_all`, `SessionLocal`, `accounts.seed`, `threading.Thread.start`; không mock lifespan. Bỏ mock thread trước các lượt `TestClient` (client tự tạo thread). Gọi `tokenize` và assert `tokenize('  Hợp đồng  lao động ') == ['hợp', 'đồng', 'lao', 'động']` cả khi môi trường test đã cài `underthesea`. Với auth tắt chỉ trong smoke, dùng `TestClient` thử `POST /api/intel/scan` và `GET /api/intel/inbox`: đều 501 đúng detail, không thêm import bị chặn. Nộp lệnh/script smoke và kết quả để Reviewer chạy lại, không thêm file tracked.
5. Chạy process local khác (`VERCEL_DEMO=false`): patch DB/seed/thread/scheduler bằng mock no-op rồi vào/ra `app.router.lifespan_context(app)` qua `asyncio.run`; assert mở DB tạo extension/bảng, gọi seed/warm-up một lần, scheduler start/stop với `INTEL_ENABLED=true`. Dùng `rg` xác nhận digest không tham chiếu `scheduler.TZ` và danh sách án lệ vẫn dùng hàm đọc hiện có.

## Ngoài phạm vi
Không tách requirements, cấu hình deploy, bootstrap Neon, sửa auth/LLM/allowlist, thay dữ liệu hoặc gọi mạng. Không đưa trạng thái trung gian này lên Internet.

## Định nghĩa xong
Oracle đạt; Reviewer kết luận READY; đúng một commit `refactor(api): tách khởi động API cho bản Vercel`. Không push. Tối đa 2 lần làm lại, quá thì chuyển về Lead.
