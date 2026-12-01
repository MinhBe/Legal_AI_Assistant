# F1 — Sửa các phát hiện review G1 (Pi dev)

Đọc `.pi/runs/R1-REVIEW-G1.md`. Sửa trong repo, KHÔNG commit/push. Python `.venv/Scripts/python.exe`.

1. (Major 2) Khử trùng lặp giữ đa xuất xứ: chunk trùng nội dung giữ danh sách `sources[]` (doc_id, doc_title, provision_ref) thay vì chỉ nguồn đầu; `explain`/kết quả trả đủ nguồn; nhãn eval khớp theo bất kỳ nguồn nào.
2. (Major 3) Khi index ghi `data/demo/qdrant/INDEX_MANIFEST.json` (sha256 file model.onnx + tokenizer, số chiều, số điểm, thời điểm); eval và retriever so khớp, lệch thì báo lỗi rõ, yêu cầu index lại.
3. (Major 1) Không đổi Qdrant local; thêm docstring + mục README ngắn: chỉ mở index local do chính máy tạo; production dùng Qdrant server (`QDRANT_URL`).
4. (Minor 4) Bản ghi thiếu `document_id` → không tạo node null; đếm vào `stats.json` mục `missing_document_id`.
5. (Minor 5) `LAWVN_GOLD_DIR` phải resolve nằm trong repo, nếu không thì báo lỗi.
6. (Minor 6) Type hint API công khai; `rrf_k` phải > 0 kiểm ở constructor.
Thêm test cho 1, 2, 4, 6. Chạy lại build → index → eval, cập nhật bảng metric. Tối đa 2 vòng tự sửa.

Báo cáo `.pi/runs/F1-REPORT.md`: thay đổi, lệnh + kết quả, bảng metric mới. Dòng cuối `STATUS: DONE|BLOCKED <lý do>`.
