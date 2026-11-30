# VERCEL-002 — Đóng gói Function Python nhẹ

> **Claude 23/11 16:18:** BỎ bước build Docker local (ảnh có torch, build >45 phút, treo vòng). Ghi "chưa đo được"; không chạy `docker build`.

> **Mức duyệt giai đoạn demo (Minh 23/11: miễn dùng được):** Reviewer chỉ trả CHANGES/REJECT khi: lệch hình ảnh hoặc hành vi so với bản chuẩn, chức năng hỏng, typecheck/build lỗi, hoặc chạm file ngoài phạm vi. Lỗi nhỏ về a11y (focus, Escape, aria-label), icon phụ, tinh chỉnh không làm hỏng việc dùng: ghi dưới mục "Ghi chú để sau" và vẫn trả READY.

- **Cỡ:** /med · **Vai:** Dev (`pi-role dev`) · **Nhánh:** `demo/vercel-backend`
- **Trần:** 50 request, 30.000 token đầu vào không cache, 50 phút. Chạm trần thì dừng và nộp phần đã có.
- **Điều kiện bắt đầu:** `VERCEL-001` READY.

## Mục tiêu
Làm bước 2 của `docs/vercel-deploy-plan.md` §6: tạo một Function ASGI cho API Vercel mà không mang OCR/ML; giữ Docker local cùng tập tính năng hiện có.

## Phạm vi
- File được sửa (5): `backend/api/index.py`, `backend/vercel.json`, `backend/requirements.txt`, `backend/requirements-local.txt`, `backend/Dockerfile`.
- File cần đọc (`rg -n` trước, chỉ đọc đoạn liên quan của file >300 dòng): năm file trên nếu có; kế hoạch §2, §3, §5, §6.2; `backend/app/main.py`; `backend/app/api/routes.py` (`health`, `graph_route`, `_demo_questions`); `backend/requirements-ml.txt`, `docker-compose.yml` (build context local); `backend/Dockerfile.demo` và `backend/Dockerfile.space` (chỉ kiểm phạm vi ảnh hưởng).
- Với Root Directory `backend/`, Framework Preset Other, `api/index.py` chỉ export `from app.main import app`, không chạy Uvicorn. Cấu hình `functions` cho `api/index.py` và `maxDuration` theo gói mục tiêu đã xác nhận; nếu chưa biết gói, trình rõ giả định và để gate Vercel BLOCKED. Map `/api/:path*` và `/health` vào cùng Function; ASGI phải thấy method, path và query gốc, không thêm `/api` lần nữa và không redirect. Không thêm rewrite bắt URL lạ ngoài hai nhóm này.
- Bundle loại model, cache, môi trường Python cục bộ, tests, dump/dữ liệu thô và tệp nhạy cảm; không loại cả cây `app/` hay tài nguyên cần để import/chạy luật. Không thêm bản sao mẫu ở bước này: file mẫu hiện chỉ tracked tại `frontend/lib/demo/cases.json`, ngoài root API. Nếu cloud/chat còn dựa vào danh sách, Lead phải chốt cách đóng gói fixture công khai đã duyệt trước Preview; không coi tập mẫu rỗng là feature đã đạt.
- `requirements.txt` chỉ giữ phần serverless (FastAPI, Pydantic/Settings, Loguru, SQLAlchemy, psycopg binary, pgvector, HTTPX, SDK OpenAI/Anthropic, python-docx, python-multipart và phụ thuộc import cần thiết). Phần local bổ sung nằm trong `requirements-local.txt` (`-r requirements.txt`); Dockerfile local copy cả hai file trước bước cài và cài manifest local. Giữ các lớp ffmpeg/Whisper/Chromium hiện có; không kéo các lớp đó vào bản online. Ghi rõ các manifest consumer cũ ngoài phạm vi nếu muốn rebuild ảnh legacy về sau; không tuyên bố đã kiểm các ảnh đó.

## Oracle (Reviewer tự chạy)
1. Kiểm `git diff --name-only <base>..HEAD` của riêng Dev: chỉ năm file trên (không tính `.pi/`, `contracts/`, `docs/design/chi-phi.csv`).
2. Từ `backend/`, chạy `python -m json.tool vercel.json` và `python -m compileall -q api`; trên Linux với Python 3.12, cài `requirements.txt` vào venv trống ngoài repo rồi chạy `python -m pip check`. Kiểm `python -m pip list` không có torch, sentence-transformers, underthesea, faster-whisper, playwright, Pillow, pypdfium2, langgraph, duckdb, langfuse, mcp. Từ thư mục tạm sạch, thêm `backend/` qua `PYTHONPATH`, đặt `VERCEL_DEMO=true` và các giá trị test giả, chạy `python -c "from api.index import app; from app.main import app as main; assert app is main"`. Chạy lại smoke import/lifespan của VERCEL-001 trong chính venv nhẹ. Từ gốc repo chạy `docker build -f backend/Dockerfile -t lawvn-local-contract backend`; kiểm bằng `docker run --rm lawvn-local-contract python -m pip check` và import `app.main` trong image (không chạy server). Không dùng Docker build context có file bí mật; nếu cần, dùng bản sao chỉ gồm file tracked hoặc báo BLOCKED.
3. Nếu nộp dẫn chứng `file:dòng`, chạy `python -X utf8 .pi/bin/check-citations.py <file> --repo .` trước commit; phải báo 0 lỗi.
4. Kiểm cấu hình và tuyến trên bản build cục bộ Vercel đã được cấp quyền, dùng ASGI stub tạm thời chỉ trong workspace test: stub echo scope, gọi `GET /health`, `GET /api/graph?query=hop%20dong&top_k=7`, `POST /api/search?check=1` với JSON. Assert nguyên method/path/query và POST body; `/duong-dan-khong-co` trả 404. Không dùng stub trong commit. TestClient gọi thẳng ASGI chỉ là smoke của entrypoint, không thay gate rewrite. Nếu thiếu CLI/link/build sandbox được duyệt, ghi BLOCKED, không deploy để lấy bằng chứng.
5. Dùng `du -sm` trên **Function artifact đã bung** dưới `.vercel/output/functions/`, ngưỡng <250 MiB, và kiểm danh sách file không có các nhóm tệp bị loại ở phạm vi trên (chỉ in đường dẫn/rule, không in nội dung nhạy cảm). Ghi `maxDuration`, thời gian cold import đo được và hạn mức tổng cho LLM/retry cần giao bước 5; chưa coi hạn mức runtime LLM đã được thi hành. Nếu chưa có artifact, chỉ ghi số đo proxy venv (nếu có), không gọi đó là bundle size.

## Ngoài phạm vi
Không sửa frontend, Dockerfile legacy/ảnh đã phát hành, bootstrap, retrieval, allowlist, auth, router LLM hoặc dữ liệu mẫu. Không link/pull cấu hình dự án thật, không deploy, không dùng Neon/gọi LLM thật, không đọc file bí mật. Bản trung gian này không được public.

## Định nghĩa xong
Oracle đạt; Reviewer kết luận READY; đúng một commit `build(deploy): đóng gói API Python nhẹ cho Vercel`. Không push. Tối đa 2 lần làm lại, quá thì chuyển về Lead.
