# LawVN demo: chỉ Vercel + Neon

**Đã đối chiếu mã:** các đường dẫn dưới đây là hiện trạng. **Đề xuất, chưa chạy:** cấu hình, restore, kích thước gói và smoke test. Không dùng Modal, HF Space, GPU hay tiến trình nền. Demo chỉ dùng dữ liệu công khai/hư cấu đã duyệt; không dùng cho hồ sơ thật.

## 1. Gỡ import nặng khỏi đường khởi động

- **OCR đang bị import ngay:** `backend/app/main.py:15` và `backend/app/main.py:25` → `backend/app/api/routes.py:31–35` / `backend/app/intel/scheduler.py:30` → inbox và án lệ kéo `upload.service` (`backend/app/intel/inbox.py:31–32`, `backend/app/intel/precedents.py:32–33`) → `backend/app/upload/service.py:21` → `pypdfium2` và Pillow (`backend/app/upload/extract.py:18–19`). Chuyển import quét/phân tích/inbox vào nhánh local sau cờ `VERCEL_DEMO`; chuyển import ghi/nạp ở module án lệ vào hàm crawler để giữ API đọc. Bỏ phụ thuộc scheduler của digest (`backend/app/api/routes.py:1205`): dùng `ZoneInfo` tại phần đọc.
- **RAG:** `backend/app/api/routes.py:30` → `backend/app/graph/builder.py:29` → `backend/app/rag/search.py:16–17` → `backend/app/rag/embeddings.py:19` → `backend/app/rag/text.py:14–15` thử import `underthesea` ngay. Gói nhẹ bỏ thư viện này; dùng tokenizer theo âm tiết (BM25 có import riêng ở `backend/app/rag/bm25.py:32–36`). SentenceTransformer và CrossEncoder đã lazy (`backend/app/rag/embeddings.py:50`, `backend/app/rag/rerank.py:22`); giữ hashing và tắt rerank (`backend/app/config.py:124–129`). Dù import lazy, `sentence-transformers` trong `backend/requirements.txt:17–19` vẫn kéo torch lúc build.
- **Âm thanh/crawler không phải import ML lúc boot:** STT chỉ vào handler (`backend/app/intake/routes.py:104`, `backend/app/intake/routes.py:159`); NumPy nạp khi import module STT và Whisper nạp lười (`backend/app/intake/stt.py:18`, `backend/app/intake/stt.py:50`, `backend/app/audio/transcribe.py:25`). Playwright chỉ nạp khi mở renderer (`backend/app/intel/fetch.py:194`). Bản online chặn các handler này. Tách lifespan demo khỏi DDL/seed, warm-up thread và scheduler start/stop (`backend/app/main.py:28–51`); seed/migrate chạy một lần ngoài Function.

## 2. Hai Vercel projects, chung repo

- **Web** — Root Directory `frontend/`, Next.js. Xóa rewrite sang HF ở `frontend/vercel.json:4–9`, giữ framework. Dùng rewrite `/api/:path*` sẵn có ở `frontend/next.config.ts:5–10` với `API_INTERNAL_URL` trỏ về API project. Giữ fetch cùng origin: `frontend/lib/api.ts:7` mặc định base rỗng; `frontend/lib/api.ts:45–60` chuyển bearer và client ID. Kiểm tra SSE tới trình duyệt không bị đệm.
- **API** — Root Directory `backend/`, Framework Preset Other. Tạo `backend/api/index.py` export ASGI `from app.main import app`, không chạy Uvicorn. `backend/vercel.json`: cấu hình `functions` cho `api/index.py` (thời lượng theo gói, loại cache/model/data thô/tests khỏi bundle), rewrite `/api/:path*` và `/health` vào Function; kiểm tra ASGI nhận nguyên method/path/query, kể cả `GET /api/graph`. Chỉ bundle fixture công khai cần thiết, gồm mẫu chat ở đường dẫn mà `backend/app/api/routes.py:371–376` đọc nếu vẫn dùng danh sách này.
- Dùng `backend/requirements.txt` làm manifest nhẹ cho Vercel; chuyển phần phục vụ desktop/local sang `backend/requirements-local.txt` và cập nhật Dockerfile local. Giữ FastAPI, Pydantic/Settings, Loguru, SQLAlchemy, `psycopg[binary]`, pgvector, HTTPX, OpenAI/Anthropic SDK, `python-docx`, `python-multipart` (các route `File`/`Form` vẫn đăng ký). Không cài torch, sentence-transformers, underthesea, faster-whisper, Playwright, OCR/PDF/Pillow, LangGraph, DuckDB, Langfuse hoặc MCP; giữ dependency bắc cầu bắt buộc. Gate: cold import, kiểm tra danh sách gói, đo bundle dưới ~250 MB và đặt ngân sách tổng cho LLM/retry thấp hơn `maxDuration`.
- **Cloud-only:** `NO_LOCAL_FOR_C` hiện chỉ bỏ local khi có tuyến cloud, còn A/B vẫn gọi local (`backend/app/llm/router.py:272–298`); `no_local=demo` ở chat chỉ áp dụng cho câu mẫu hợp lệ (`backend/app/api/routes.py:389–391`, `backend/app/api/routes.py:407`). Với profile Vercel: không probe/gọi Ollama kể cả `/health` (đang probe ở `backend/app/llm/router.py:319–324`); chỉ gửi mức C qua gateway hiện tại, từ chối A/B bằng thông báo rõ ràng, thiếu cấu hình cloud thì báo lỗi sớm. Không chuyển A/B lên cloud.

## 3. Biến môi trường — Minh điền

- **Web:** `API_INTERNAL_URL`, `NEXT_PUBLIC_VERCEL_DEMO` (cờ UI mới). Không cần `NEXT_PUBLIC_API_BASE_URL` với rewrite cùng origin.
- **API:** `DATABASE_URL`, `VERCEL_DEMO` (cờ mới), `AUTH_REQUIRED`, `AUTH_SECRET`, `EMBEDDER`, `EMBED_DIM`, `RERANK_ENABLED`, `SEARCH_MODE`, `BM25_TOKENIZER`, `INTEL_ENABLED`, `LANGFUSE_ENABLED`, `NO_LOCAL_FOR_C`, `CLOUD_FIRST_FOR_C`, `CLOUD_LLM_TIMEOUT`.
- **LLM trên API:** `DAHL_TOKEN_1`; tùy chọn `CLOUD_LLM_BASE_URL`, `CLOUD_LLM_MODEL`, `CLOUD_LLM_FALLBACK_MODELS`, `CLOUD_LLM_API_KEY_ENV`, `CLOUD_LLM_KEYS_DIR`; nếu dùng Gemini bổ sung `GEMINI_FOR_C`, `GEMINI_API_KEY`. Không đóng gói thư mục key (`backend/app/config.py:224–253`).
- **Bootstrap ngoài Function:** `DEMO_LOGIN_USERNAME`, `DEMO_LOGIN_PASSWORD` (biến mới, chỉ cho bước seed). API dùng secret ký ổn định; không đi theo nhánh lưu file của `backend/app/auth/tokens.py:34–54`. Không seed tài khoản quản trị mặc định; cấp tài khoản demo đúng quyền cho các màn hình được mở.

## 4. Nạp snapshot vào Neon

Dùng database trống trên nhánh demo cô lập, kết nối **direct** bằng role có quyền tạo extension, TLS bắt buộc. Snapshot dự kiến là SQL nén, gồm schema + dữ liệu được chọn (`tools/deploy.py:128–136`); không tìm thấy `data/deploy/lawvn_corpus.sql.gz` trong checkout tác vụ. Minh cung cấp bản đã duyệt trước khi chạy. Kiểm tra cả nội dung bảng upload, metadata và mẫu, không chỉ danh sách tên bảng (`tools/deploy.py:33–39`); không đưa dữ liệu cá nhân/tài liệu riêng lên Neon.

Trong Bash, đặt thông tin kết nối libpq qua `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGSSLMODE`; `psql` hỏi mật khẩu nếu cần. Không dán URL chứa mật khẩu vào lệnh:

```bash
set -euo pipefail
gzip -t data/deploy/lawvn_corpus.sql.gz
psql -X -v ON_ERROR_STOP=1 -c 'CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public; CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;'
gzip -dc data/deploy/lawvn_corpus.sql.gz | psql -X -v ON_ERROR_STOP=1 --single-transaction -f -
psql -X -v ON_ERROR_STOP=1 -c 'SELECT count(*) FROM public.legal_node; SELECT count(*) FROM public.intel_item; SELECT count(*) FROM public.doc_template;'
```

Sau restore, đặt `search_path` của role API gồm `public` (xem `tools/deploy.py:160–164`), bổ sung các bảng vận hành còn thiếu rồi seed tài khoản demo ngoài Function. API demo dùng `DATABASE_URL` direct và SQLAlchemy `NullPool` để tránh giữ kết nối theo instance; smoke test với số kết nối giới hạn. Chưa dùng pooler vì deploy cũ ghi nhận lỗi `search_path` với bảng không kèm schema (`tools/deploy.py:193–195`). Xác nhận có tin mẫu và ít nhất một mẫu soạn đã khóa.

**Vector:** `_vector` dùng ngay vector có trong DB (`backend/app/rag/search.py:65–78`); cùng số chiều không chứng minh cùng mô hình/tokenizer. Trước khi bật nhánh vector/hybrid, tính lại vector `legal_node` **ngoài Vercel** bằng đúng hashing/tokenizer của gói API và đúng chiều cột (tái dùng `backend/scripts/reembed.py:26–43`). Trong lúc chưa xác minh/backfill, dùng BM25 theo âm tiết (cache bộ nhớ hoặc `/tmp`, không ghi `/app/data/cache` như `backend/app/rag/bm25.py:23`, `backend/app/rag/bm25.py:78–87`). Không dùng route tổng hợp án lệ vector với embedding cũ (`backend/app/rag/search.py:204–218`).

## 5. Hợp đồng endpoint của bản online

| Chạy sau khi làm contract | Giới hạn |
| --- | --- |
| `GET /health`, `POST /api/chat` | Chat SSE chế độ `law`, không `use_uploads`; phải có câu trả lời kèm trích dẫn mở được. |
| `GET /api/documents`, `/api/law/{node_id}`, `/api/law/verify`, `/api/law_as_of`, `/api/node/{node_id}/history`; `POST /api/search`; `GET /api/graph` | Chỉ kho demo; graph `mode=law`, không uploads. |
| `POST /api/draft/{preview,export}`; `GET /api/docgen/templates[/{tid}]`; `POST /api/docgen/lint`, `/api/docgen/templates/{tid}/generate` | NĐ30 preview/DOCX và soạn từ mẫu đã khóa; không chỉnh mẫu/LLM suggest. |
| `POST /api/contract/review` | Dán văn bản mẫu; `/api/contract/review-file` gọi extractor (`backend/app/contract/routes.py:26–38`), không hỗ trợ online. |
| `GET /api/intel/{items,runs,digest,alerts,precedents,domains}` và `GET /api/intel/subscriptions[/{id}/feed]` | Chỉ snapshot; seed subscription mẫu cho `/theo-doi`, bỏ POST đánh dấu đã đọc tự động (`frontend/app/theo-doi/page.tsx:62–64`). Hiện ngày snapshot, không hứa cập nhật trực tiếp. |
| `POST /api/auth/login`, `GET /api/auth/me` | Đăng nhập demo; quota chat theo DB; không coi limiter trong bộ nhớ là hạn mức toàn hệ thống. |

API đã biết nhưng ngoài danh sách trả HTTP 501 `{"detail":"Chưa hỗ trợ trên bản online"}` (kể cả các biến thể chat/graph bị chặn); URL lạ vẫn 404. Gồm STT backend, upload/OCR, crawler/probe, inbox, thao tác ghi tin/đăng ký, admin/dev, intake nền, PV/agents, và các luồng ngoài demo. WebSocket STT không được mở; UI hiện cùng thông báo (HTTP vào path STT trả 501). Mic dùng `SpeechRecognition`/`webkitSpeechRecognition` nếu có, chỉ đưa chữ vào ô nhập; trình duyệt không hỗ trợ/từ chối quyền thì cho gõ tay.

## 6. Contract giao Dev (theo thứ tự; mỗi dòng ≤5 file)

1. **Tách imports/lifespan** — `backend/app/main.py`, `backend/app/config.py`, `backend/app/api/routes.py`, `backend/app/intel/precedents.py`. Gate: không kéo OCR/ML/crawler khi import online; không DDL, seed hay thread lúc khởi động; local vẫn chạy như cũ.
2. **Bundle Python** — `backend/api/index.py`, `backend/vercel.json`, `backend/requirements.txt`, `backend/requirements-local.txt`, `backend/Dockerfile`. Gate: cold import từ gói nhẹ, route giữ nguyên URL, đo size và thời lượng; kiểm tra lại build Docker local.
3. **Bootstrap Neon + auth** — `backend/scripts/bootstrap_vercel_demo.py`, `backend/app/db/base.py`, `backend/app/auth/accounts.py`, `backend/app/auth/roles.py`, `backend/app/auth/tokens.py`. Gate: restore nhánh mới và bootstrap hai lần không nhân bản; login rồi gọi `/me`, graph, draft và intel được với tài khoản demo không có quyền admin.
4. **Truy hồi** — `backend/app/rag/bm25.py`, `backend/app/rag/search.py`, `backend/scripts/reembed.py`, `backend/tests/test_vercel_search.py`. Gate: BM25 cold start trên filesystem chỉ đọc; so khớp chiều/thuật toán trước khi bật vector; search/graph/trích dẫn cùng kho.
5. **Cloud + bề mặt demo** — `backend/app/llm/router.py`, `backend/app/api/routes.py`, `backend/app/main.py`, `backend/app/api/vercel_demo.py`, `backend/tests/test_vercel_demo.py`. Gate: allowlist method/path, auth vẫn chạy, A/B không rời hệ thống, không gọi Ollama, SSE có kết thúc và tính quota, đường tắt quét/upload trả 501 trước khi làm việc.
6. **Nối web + mic** — `frontend/vercel.json`, `frontend/next.config.ts`, `frontend/lib/api.ts`, `frontend/components/voice/VoiceIntake.tsx`, `frontend/lib/voice/mic.ts`. Gate: same-origin login, SSE và mic/nhập tay; không còn gọi backend STT online.
7. **Màn hình demo** — `frontend/app/tin-moi/page.tsx`, `frontend/app/theo-doi/page.tsx`, `frontend/app/ra-soat-hop-dong/page.tsx`, `frontend/app/soan-thao/page.tsx`, `frontend/components/chat/Sidebar.tsx`. Gate: tắt thao tác không hỗ trợ. Sau khi Minh duyệt Preview, lưu kết quả smoke: login → chat có trích dẫn mở được → tra cứu/graph → soạn → rà soát văn bản mẫu → đọc snapshot; ghi lại cold start, bundle size, SSE time-to-first-event và thời gian hoàn tất.

## 7. Ghi chú của Claude (23/11)
- Dump `data/deploy/lawvn_corpus.sql.gz` đã chép vào checkout này (không commit, file dữ liệu lớn).
- Minh (23/11): demo không cần phân quyền chặt, có gì đâu mà giấu; tài khoản demo được xem đủ màn hình. Phân quyền chặt để khi scale up.
- Biến môi trường và khoá: Minh tự điền trên Vercel. Dev không đọc .env, không in khoá.

## 8. Minh 23/11 18:56: dùng lại cái cũ, chỉ thay UI
- Neon ĐÃ CÓ dữ liệu từ bản Modal cũ (`tools/modal_app.py`, secret `lawvn-db`). Không restore dump, không seed lại kho; bootstrap chỉ được chạy phần idempotent (extension, tài khoản demo nếu thiếu).
- Dùng đúng tên biến cũ: `DATABASE_URL`, `LAWVN_ADMIN_PASSWORD`, `DAHL_TOKENS` (thay cho `DAHL_TOKEN_1`). Không đổi logic API, chỉ gọt phụ thuộc để chạy trên Vercel; frontend V5.5 gọi đúng các endpoint cũ.
