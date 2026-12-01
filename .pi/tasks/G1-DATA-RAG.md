# G1 — Data pipeline + Qdrant RAG có giải thích + eval nền (Pi dev)

Repo: `E:\LawVN-Lab\source\lawvn-integrated`, nhánh `demo/interview-agentic` (đã có). KHÔNG commit, KHÔNG push — Claude commit sau khi review.

## Nguồn dữ liệu (chỉ đọc)
`GOLD = data/demo/input` (bản sao từ WEB_QUALITY_FACTORY/LAWVN_V7_GOLD_INTEGRATION; mọi đường dẫn đều trong repo, thư mục data/demo đã gitignore)
Dùng: CANONICAL_DOCUMENTS (163), LEGAL_PROVISIONS (2303), RETRIEVAL_CHUNKS (2279), LEGAL_RELATIONSHIPS (526), EVALUATION_DATASET (726), README.md. Nội dung thật nằm trong trường `record`. Đọc README + vài dòng mẫu trước khi viết code. Corpus là staging (Gold approved 0) → gắn nhãn `quality_status` vào payload, không giả là bản chính thức.

## Việc cần làm
1. `scripts/demo/build_corpus.py` (đường dẫn GOLD qua env `LAWVN_GOLD_DIR`): chuẩn hoá Unicode NFC + khoảng trắng, bỏ rỗng, khử trùng lặp theo hash nội dung, ghi ra `data/demo/corpus/`: `chunks.jsonl` (chunk_id, doc_id, doc_title, provision_ref Điều/Khoản/Điểm, text, quality_status), `kg_nodes.jsonl`, `kg_edges.jsonl` (Văn bản→Điều→chunk + quan hệ trong LEGAL_RELATIONSHIPS: sửa đổi/thay thế/hướng dẫn…), `eval.jsonl` (question, expected chunk/provision/doc ids, split), `stats.json` (số dòng vào/ra, số bị loại theo lý do).
2. `backend/app/agentic_demo/retriever.py`: lai (hybrid) dense + BM25, hợp nhất bằng RRF.
   - Dense: model local `data/models/semantic-e5-small` (tiền tố `query: `/`passage: `), Qdrant qua `langchain-qdrant` `QdrantVectorStore`; mặc định Qdrant local mode `QDRANT_PATH=data/demo/qdrant`, nếu có `QDRANT_URL` thì dùng server.
   - Sparse: `rank-bm25` trên token tiếng Việt đơn giản (lowercase, bỏ dấu câu).
   - Mỗi kết quả trả `explain`: dense_score, dense_rank, bm25_score, bm25_rank, rrf_score, matched_terms, provision_ref, quality_status. Đây là dữ liệu "vì sao RAG trả đoạn này" cho Langfuse/UI ở G2.
3. `scripts/demo/index_qdrant.py`: embed theo lô 32, `torch.set_num_threads(2)`, idempotent (id = chunk_id), in thời gian + RAM.
4. `scripts/demo/eval_retrieval.py`: recall@5, recall@10, MRR@10 cho dense / bm25 / hybrid trên eval split; ghi `data/demo/eval/retrieval_eval.json`.
5. Test pytest `backend/tests/test_agentic_demo_retriever.py`: fixture nhỏ, embedder giả (không tải model), kiểm RRF và trường explain.

## Ràng buộc
- Máy yếu (RAM trống ~1–2 GB): không chạy song song, không tải model mới, không docker. Python: `.venv/Scripts/python.exe` trong repo (đã có torch, sentence-transformers). Chỉ được `.venv/Scripts/python.exe -m pip install`: `qdrant-client`, `langchain-core`, `langchain-qdrant`, `rank-bm25`; thêm vào `backend/requirements-local.txt`.
- Không đọc/in `.env`, không ghi khoá bí mật. Không sửa `deploy/app-v55` hay `backend/app/legal_b`.
- Code ngắn gọn, có docstring tiếng Việt ngắn giải thích vì sao.
- Giới hạn: tối đa 2 vòng tự sửa khi test fail; nếu vẫn fail thì dừng và báo.

## Báo cáo (ghi vào `.pi/runs/G1-REPORT.md`)
Danh sách file, lệnh đã chạy + kết quả (pytest, số chunk index, thời gian, bảng metric dense/bm25/hybrid), vấn đề còn lại. Dòng cuối: `STATUS: DONE` hoặc `STATUS: BLOCKED <lý do>`.

- Không truy cập thư mục ngoài repo (không có quyền); mọi thứ cần đã nằm trong repo.
