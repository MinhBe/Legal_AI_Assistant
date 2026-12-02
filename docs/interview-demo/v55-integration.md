# V5.5 local (8766): tích hợp V7, giọng nói và biểu mẫu

App giữ shell, bố cục và điều hướng V5.5 trong `deploy/app-v55/index.html`; các điểm gắn nằm trong `backend/app/legal_b/local_v55.py` và JS/CSS local. Tài khoản `X-LawVN-Demo-Account` là danh tính **demo loopback**, không phải SSO. Không đưa cổng này ra mạng.

## Sơ đồ thành phần

```text
V5.5 / 8766 ── tài khoản demo + kiểm tra loopback/origin
├─ Chat khách / trợ lý luật sư, quản lý
│   ├─ câu hỏi luật → guard → nhận diện ngôn ngữ → dịch nếu cần
│   │   → V7 (BM25 + E5, Qdrant hoặc pgvector) → Unicorn → DAHL GLM
│   │   → kiểm trích dẫn chunk/Điều → SSE khách hoặc lượt chat trợ lý
│   ├─ ảnh/PDF → OCR tại máy → guard → V7 → trích đoạn và căn cứ, không LLM cloud
│   └─ lệnh nội bộ, /luatsu → tuyến sẵn có của V5.5 / runtime 8765
├─ Mic → lawvn-voice → PhoWhisper tiếng Việt → chèn nháp, không tự gửi
└─ Biểu mẫu → iframe cùng origin → schema duyệt → điền, duyệt → tải Word
```

Luồng pháp luật dùng `agentic_demo` trực tiếp, không cần dịch vụ 8011. App dùng chính sách `current` của V7; nếu câu hỏi thỏa quy tắc mốc lịch sử của retriever, mã nguồn quyết định mốc từ câu gốc, không từ bản dịch. Kho staging **chưa được luật sư đối chiếu**. Lượt V7 và lời gọi model biểu mẫu ghi trace `variant=v55` kèm model thực trả về và tuyến LLM khi có suy luận; usage ghi cùng metadata vào audit ledger, số token thiếu vẫn để trống. Voice chỉ ghi bản chép đã che vào trace, không lưu partial hay âm thanh gốc. Kết quả tệp chat không chuyển nội dung OCR sang LLM cloud.

## Điểm gắn HTTP / WebSocket

| Route | Phạm vi |
| --- | --- |
| `POST /api/chat` | Khách; chat SSE hiện có, thêm sự kiện `input_meta` (`source`, `language`) và căn cứ V7. `/luatsu` vẫn vào hàng đợi hiện có. |
| `POST /api/manage/assistant/message` | Luật sư/quản lý; câu hỏi pháp luật đi V7, tra dữ liệu nội bộ, lệnh và thao tác có xác nhận đi tuyến cũ. |
| `POST /api/assistant/research/file` | Khách, luật sư, quản lý; multipart `file` và `question` tùy chọn, tối đa 10 MiB, một ảnh/PDF/DOCX. Trả căn cứ V7 và nhãn nguồn/ngôn ngữ. |
| `POST /api/voice/asr`, `WS /api/voice/asr/stream` | Khách, luật sư, quản lý. POST dùng header tài khoản; WS cùng origin dùng subprotocol `lawvn-demo.<account>` (mã vai demo, không phải secret). |
| `GET /api/voice/lawvn-voice.js`, `GET /api/voice/lawvn-voice-worklet.js` | JS tĩnh trên loopback; không chứa dữ liệu tài khoản. |
| `GET /forms?account=<account>` | Khung UI cho luật sư/quản lý. API luôn kiểm tra header tài khoản độc lập với tham số của UI. |
| `GET /api/demo/forms/templates[/{id}]` | Quản lý xem mọi mẫu; luật sư chỉ xem mẫu đã duyệt. |
| `POST /api/demo/forms/templates`, `PUT /api/demo/forms/templates/{id}` | Quản lý tải mẫu và sửa/duyệt schema theo phiên bản. |
| `POST /api/demo/forms/fill[/{thread_id}]`, `GET /api/demo/forms/documents/{id}.docx` | Luật sư điền/duyệt, chỉ truy cập lượt điền và tài liệu thuộc tài khoản mình. |

## Chuẩn bị và chạy lại (Minh/điều phối viên)

Từ thư mục repo, dùng PowerShell. Lệnh cài đặt không khởi động dịch vụ:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-local.txt
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-forms.txt
.\.venv\Scripts\python.exe -m pip install -e packages\lawvn-voice
```

- Chuẩn bị `data/demo/corpus/chunks.jsonl` đúng corpus V7, index cùng phiên bản và E5 offline tại `data/models/semantic-e5-small`. `VECTOR_BACKEND=qdrant` (mặc định) yêu cầu `QDRANT_URL` tới Qdrant server đã nạp collection `lawvn_agentic_demo_g1`. Có thể chọn `VECTOR_BACKEND=pgvector` nếu đã dựng index tương đương trong Postgres lab. V5.5 luôn đặt chính sách `current`, không nhận `TEMPORAL_MODE=all` từ môi trường. Xem [quy trình RAG V7](rag-debug-workflow.md).
- Đặt `LAWVN_VOICE_MODEL=E:\LawVN-Lab\models\phowhisper-small-ct2`. Mic cần ngữ cảnh loopback tin cậy và quyền mic của trình duyệt/HĐH. VietOCR tải artifact đúng phiên bản khi cache thiếu; chuẩn bị cache trước nếu phải chạy offline (`HF_HUB_OFFLINE=1`).
- Unicorn: `DEMO_PRIMARY_LLM_URL` và `DEMO_PRIMARY_LLM_MODEL` (mặc định `unicorn-r3`), hoặc tọa độ tunnel đã sinh theo quy trình [LLM routing](llm-routing.md). Cấp secret bằng `LAWVN_UNICORN_KEY` hoặc biến được chỉ định bởi `DEMO_PRIMARY_LLM_KEY_ENV`. Nếu cấu hình thiếu, `/health` của tunnel không đạt hoặc lời gọi Unicorn lỗi, V5.5 chuyển sang DAHL GLM khi DAHL được cấu hình. Không trỏ tới DeepSeek trực tiếp. Demo 8011 vẫn có tùy chọn Space 1.7B; không phải tuyến mặc định của V5.5.
- DAHL: cấp `DAHL_API_KEY` hoặc cấu hình `CLOUD_LLM_API_KEY_ENV` trỏ tới biến đã cấp; endpoint hợp lệ là gateway DAHL. Chat V5.5 chọn `zai-org/GLM-5.3-Flash`; biểu mẫu dùng DAHL GLM và danh sách dự phòng DAHL không chứa DeepSeek. Đặt `CLOUD_LLM_TIMEOUT` theo lab. Nên đặt `DEMO_FORMS_OCR=rapidocr` để OCR mẫu tại máy. Chỉ sử dụng hồ sơ/mẫu demo, không nhập hồ sơ thật vào tuyến soạn biểu mẫu dùng cloud.
- Langfuse tùy chọn: `LANGFUSE_ENABLED`, `LANGFUSE_HOST` (local), `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`. Khi chưa bật, xem trace JSON tại `data/demo/v55-traces/` và trace quy trình Word ở `data/forms/v55/trace/`.
- `LAWVN_LAB_DB_ENV` là đường dẫn cấu hình Postgres lab do Minh cấp; script restart hiện gán đường dẫn lab chuẩn của nó. Script dùng `python` trên `PATH`: kích hoạt `.venv`, kiểm tra interpreter trước khi chạy.

```powershell
. .\.venv\Scripts\Activate.ps1
# Đặt các biến lab nói trên trong cùng phiên PowerShell, không in giá trị secret.
powershell -ExecutionPolicy Bypass -File scripts\restart_v55_management.ps1
```

Script yêu cầu hai dịch vụ local đã chạy, kiểm tra job đang thực thi, tạo backup Postgres bằng `pg_dump`, in SHA-256 backup rồi mới restart 8765/8766. Sau `READY DB_BACKUP=…`, mở `http://127.0.0.1:8766/` và thử chat Việt/Anh, mic, một ảnh/PDF và luồng quản lý duyệt mẫu → luật sư tải Word. Không chạy script nếu chưa được phép dừng dịch vụ.

## Giới hạn và kiểm chứng

- Tệp chat chỉ trả trích đoạn có căn cứ, không gửi file hoặc văn bản OCR cho model cloud. Lượt tệp của trợ lý nội bộ hiển thị trong phiên UI, không thêm vào lịch sử hội thoại hồ sơ. `/luatsu` vẫn chỉ gửi metadata đính kèm cho luồng hồ sơ. Phân luồng câu hỏi luật ở trợ lý nội bộ dựa trên dấu hiệu chủ đề; những yêu cầu không khớp vẫn đi tuyến nội bộ cũ.
- Mic dùng một phiên ASR mỗi tiến trình; một lượt tối đa 120 giây / 15 MiB. OCR và Word cần soát thủ công; PDF scan có thể mất bố cục, `.doc` cũ tùy bộ chuyển đổi. Checkpoint điền chưa duyệt nằm trong RAM; mẫu và Word đã xuất lưu dưới `data/forms/v55/`. Xem [bàn giao biểu mẫu](../forms/HANDOVER.md) về phụ thuộc và giấy phép PDF.
- Kiểm chứng tích hợp dùng `TestClient`, corpus/model stub và dữ liệu thử. Không suy ra độ chính xác OCR, chất lượng pháp lý, độ trễ, hoặc kết nối Qdrant/DAHL/Unicorn/Langfuse thật từ kết quả test này.

```powershell
Set-Location backend
$env:PYTHONPATH='tests;../scripts'
$tests = Get-ChildItem tests/test_agentic_demo_*.py, tests/test_local_v55_*.py | ForEach-Object FullName
..\.venv\Scripts\python.exe -m pytest -q -m 'not llm' @tests tests/test_local_research.py ../packages/lawvn-voice/tests
Set-Location ..
node packages/lawvn-voice/tests/ui.cjs
```
