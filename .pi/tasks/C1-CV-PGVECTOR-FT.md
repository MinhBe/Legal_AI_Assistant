# C1 — Chứng minh dòng CV: pgvector RAG + so sánh model fine-tune QLoRA (Pi dev)

Repo hiện tại `lawvn-integrated`, nhánh `demo/interview-agentic` (HEAD 7f5f454). KHÔNG commit/push. Python `.venv/Scripts/python.exe`. KHÔNG sửa `backend/app/legal_b/*`. Server 8011 đang chạy — không dừng nó trừ khi cần khởi động lại để test, và khi đó chạy `scripts/demo/start_demo.ps1`.

## A. pgvector chạy song song Qdrant (dòng CV "embedding + pgvector")
- Postgres có pgvector: container `lawvn-local-p0-db` (127.0.0.1:55432). Thông tin kết nối đọc bằng code từ file trỏ bởi biến `LAWVN_LAB_DB_ENV` (mặc định `E:\LawVN-Lab\services\local-p0-b01\postgres.env`) — KHÔNG in/ghi giá trị. Tạo schema riêng `agentic_demo` (không đụng bảng sẵn có), bảng `chunks(chunk_id uuid pk, doc_id, provision_ref, text, payload jsonb, embedding vector(384))` + chỉ mục HNSW cosine + chỉ mục GIN tsvector (hoặc pg_trgm) cho từ khoá.
- `backend/app/agentic_demo/pg_store.py`: store cùng giao diện dense mà `HybridRetriever` dùng (thêm adapter nếu cần), chọn bằng `VECTOR_BACKEND=qdrant|pgvector`. Tái dùng `backend/app/rag/*` nếu hợp.
- `scripts/demo/index_pgvector.py` (idempotent, cùng vector E5 + manifest như Qdrant), `scripts/demo/compare_vector_backends.py`: trên holdout — recall@5/10, MRR@10, latency p50/p95 mỗi truy vấn, dung lượng index, cho Qdrant vs pgvector (dense và hybrid). Ghi `data/demo/eval/vector_backends.json` + bảng trong báo cáo.

## B. So sánh model gốc vs fine-tune (dòng CV "QLoRA Qwen2.5-7B")
- Đọc `finetune/README.md`, `finetune/eval_kaggle.py`, `finetune/train.py` để nắm dữ liệu/format đã dùng. Ollama local có `qwen2.5:7b` (gốc) và `lawvn-v1a:latest` (bản fine-tune, xác minh qua `ollama show` modelfile/metadata, ghi rõ nếu không chứng minh được nguồn gốc).
- `scripts/demo/compare_finetune.py`: 40 câu holdout (seed cố định), cùng prompt RAG + cùng căn cứ truy xuất (để so riêng năng lực sinh), chạy tuần tự từng model qua Ollama (num_thread ≤ 4, unload giữa hai model để RAM ≤ 85%). Chỉ số: tỉ lệ trích dẫn hợp lệ (verify như graph), tỉ lệ từ chối đúng khi thiếu căn cứ, độ trùng khớp với đáp án tham chiếu trong eval (ROUGE-L hoặc token F1), độ dài, latency, tokens/s. Lưu `data/demo/eval/finetune_compare.json` + 3 ví dụ cạnh nhau.
- Cho phép chọn model trong demo: `DEMO_LLM_MODEL_OVERRIDE` hoặc tham số `model=base|finetuned` trên `/api/demo/chat` và Runner (vai developer) — mặc định vẫn là DAHL.

## Ràng buộc
- Cài thêm được: `psycopg[binary]` (nếu thiếu), `pgvector` (python), `rouge-score`. Không cài gì khác.
- Không in mật khẩu DB. File < 250 dòng, docstring tiếng Việt ngắn nói vì sao.
- Test stub: chọn backend, adapter pgvector (có thể skip nếu không có DB), tham số model. Chạy `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`.
- Tối đa 2 vòng tự sửa mỗi phần; phần kẹt ghi BLOCKED.

Báo cáo `.pi/runs/C1-REPORT.md`: bảng Qdrant vs pgvector, bảng base vs fine-tune + ví dụ, cách bật trong demo. Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
