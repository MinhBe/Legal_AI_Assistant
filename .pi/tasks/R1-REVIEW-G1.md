# R1 — Review G1 (Pi review, chỉ đọc)

Review commit `ecc0968` trên nhánh `demo/interview-agentic` (`git show ecc0968 --stat`, rồi đọc các file trong `scripts/demo/`, `backend/app/agentic_demo/retriever.py`, `backend/tests/test_agentic_demo_retriever.py`). KHÔNG sửa file nào ngoài báo cáo.

Kiểm:
1. Bảo mật: lộ secret, path traversal qua biến môi trường, deserialize không an toàn, log dữ liệu nhạy cảm.
2. Đúng đắn: RRF, chuẩn hoá NFC, khử trùng lặp, ánh xạ nhãn eval (có rò rỉ train/holdout không), idempotent khi index.
3. Code sạch: trùng lặp, hàm quá dài, tên khó hiểu, thiếu type hint ở API công khai.
4. Có thể chạy `PYTHONPATH=backend .venv/Scripts/python.exe -m pytest --noconftest -p no:cacheprovider -q backend/tests/test_agentic_demo_retriever.py`.

Chỉ báo vấn đề có bằng chứng (file:dòng + kịch bản lỗi cụ thể), xếp theo mức độ (blocker/major/minor), tối đa 10 mục. Ghi `.pi/runs/R1-REVIEW-G1.md`, dòng cuối `VERDICT: PASS` hoặc `VERDICT: CHANGES <số mục blocker+major>`.
