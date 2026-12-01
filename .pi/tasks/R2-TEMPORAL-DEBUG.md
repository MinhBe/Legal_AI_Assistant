# R2 — Ưu tiên văn bản còn hiệu lực + quy trình developer xử lý RAG trả sai (Pi dev)

Repo `lawvn-integrated`, nhánh `demo/interview-agentic` (HEAD e9b2ba0). KHÔNG commit/push. Python `.venv/Scripts/python.exe`. Không sửa `backend/app/legal_b/*`. Không đụng worktree `lawvn-voice`, `lawvn-forms`. Server chạy do Claude khởi động — không khởi động server từ môi trường của bạn; test bằng TestClient/in-process.

## 1. Hiệu lực văn bản (thay lẫn BLLĐ 2012)
Ca lỗi thật: hỏi "thời gian thử việc tối đa" có lúc trích Điều 27 (BLLĐ 2012, hết hiệu lực) bên cạnh Điều 25 (BLLĐ 2019).
- Đọc `data/demo/input/README.md` + các file nguồn V7 trong `data/demo/input/` (nếu thiếu LEGAL_VERSIONS/LEGAL_RELATIONSHIPS bản đầy đủ thì báo — Claude sẽ copy thêm vào repo). Dựng `effective_status` cho mỗi văn bản/chunk: `current|superseded|unknown` + `superseded_by`, từ quan hệ thay thế/bãi bỏ và ngày hiệu lực có trong dữ liệu (KHÔNG suy đoán ngày; thiếu thì `unknown`).
- Ghi vào payload Qdrant + pgvector (cập nhật payload, không cần embed lại nếu được); `build_corpus.py` sinh trường mới.
- Retriever: mặc định lọc/hạ hạng `superseded` (cấu hình `TEMPORAL_MODE=current|all|as_of:<YYYY-MM-DD>`); câu hỏi có mốc năm ("năm 2015") thì dùng as_of. `explain` thêm `effective_status`, lý do bị hạ hạng.
- Eval: recall trên holdout trước/sau + đếm số câu top-5 có chunk superseded trước/sau.

## 2. Quy trình "RAG trả sai → xem → sửa → đo lại" (backend cho developer, không đưa cho người dùng)
- Langfuse: khi chat có `trace_id`, developer gửi phản hồi `POST /api/demo/feedback` (trace_id, nhãn lỗi `data_stale|retrieval_miss|wrong_citation|hallucination|guard_false_positive`, ghi chú) → ghi **score** + comment lên trace Langfuse, lưu `data/demo/feedback.jsonl`.
- `GET /api/demo/diagnose/{trace_id}`: tự phân loại sơ bộ từ trace: chunk superseded trong top-k → `data_stale`; câu có nhãn eval mà chunk đúng ngoài top-k → `retrieval_miss` (kèm hạng thật của chunk đúng nếu tìm thấy ở k=50); trích dẫn không nằm trong căn cứ → `wrong_citation`; guard mask/block làm mất từ khoá → `guard_false_positive`. Trả gợi ý sửa đúng lớp (dữ liệu / tham số retriever / prompt version / guard rule).
- Dataset Langfuse `lawvn-regressions`: mỗi feedback được thêm thành item; `scripts/demo/regression_eval.py` chạy lại toàn bộ dataset với cấu hình hiện tại → so điểm theo run (Langfuse dataset runs) trước/sau khi sửa.
- Thêm vào trang Runner (vai developer) panel "Chẩn đoán": nút gắn nhãn lỗi + hiện kết quả diagnose + link trace/dataset run.
- Tài liệu `docs/interview-demo/rag-debug-workflow.md`: sơ đồ 5 bước, minh hoạ bằng ca Điều 27 (trước/sau, trace id, điểm regression), bảng "thành phần nào cho người dùng / thành phần nào chỉ developer" (LangChain, LangGraph, Langfuse, Studio, Runner).

## Kiểm chứng
- Test stub: phân loại hiệu lực, TEMPORAL_MODE, diagnose từng nhãn, feedback ghi score (mock Langfuse), 403 cho vai khác developer.
- Chạy thật in-process với LLM DAHL nếu môi trường có `DEMO_LLM_KEYS_DIR`; nếu không, dùng LLM giả và ghi rõ. Không gọi DeepSeek.
- `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`.
File < 250 dòng, docstring tiếng Việt ngắn. Tối đa 2 vòng tự sửa mỗi phần.

Báo cáo `.pi/runs/R2-REPORT.md` (bảng trước/sau, ví dụ diagnose, cách dùng). Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
