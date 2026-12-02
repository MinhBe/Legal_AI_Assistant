# V3 — Voice tiếng Việt: thấy được transcript, hỗ trợ PhoWhisper (Pi dev)

Worktree hiện tại, nhánh `demo/voice-ocr`. KHÔNG commit/push, không đụng `E:\LawVN-Lab\source\lawvn-integrated`. Python `.venv/Scripts/python.exe`. KHÔNG khởi động/khởi động lại server 9000 hay 8011 (Claude làm). KHÔNG tải model, KHÔNG cài gói mới (RAM máy đang >90%, chỉ chạy test nhẹ).

Bối cảnh đã đo: câu hỏi tiếng Việt gõ chữ vào 9000 trả `ok` có trích dẫn. Câu ghi âm tiếng Việt trả `insufficient_basis`; trace chỉ thấy BM25 khớp từ rỗng ("có", "không", "nói") → nghi ASR `faster-whisper small` chép sai. Hiện không xem được transcript nên không chứng minh được.

Chỉ sửa: `backend/app/agentic_demo/{speech.py,ingest.py,tracing.py}`, phần trả JSON của `api.py`/graph chỉ để thêm trường `transcript`, `static/voice.html` (chỉ hiện dòng "Đã nghe: …"), script/test mới. Không sửa logic LangGraph/retrieve/answer/Langfuse chung.

1. **Transcript trên trace**: sau `mask_spoken` + guard, lưu `transcript_masked` (bản ĐÃ che, cắt 500 ký tự) vào output span `asr` của trace JSON và vào metadata span `asr` trên Langfuse (tag `variant=voice` đã có). Thêm `asr_quality`: `language_probability`, trung bình `avg_logprob`, max `no_speech_prob`, số segment. Kiểm tra `mask=hide_payload` của Langfuse có che metadata không; nếu có, đặt transcript vào chỗ hiện được mà vẫn chỉ là bản đã che. Không bao giờ ghi bản chép thô chưa che.
2. **Trả transcript cho người dùng**: response chat audio có `transcript` (bản đã che) để UI hiện "Đã nghe: …". Chat text không đổi.
3. **PhoWhisper**: `DEMO_ASR_MODEL` nhận thư mục CTranslate2 đã chuyển từ `vinai/PhoWhisper-{tiny,base,small}`. Khi tên/thư mục chứa `phowhisper` → ép `language='vi'`, bỏ bước detect_language. Thêm `scripts/demo/convert_phowhisper.ps1 -Size small` (dùng `ct2-transformers-converter`, `--quantization int8`, cache HF ở `E:\LawVN-Lab\cache\huggingface`, ra `E:\LawVN-Lab\models\phowhisper-small-ct2`, copy tokenizer/preprocessor). Chỉ viết script, KHÔNG chạy.
4. **Bench ASR**: `scripts/demo/bench_asr.py --models small,E:\...\phowhisper-small-ct2 --dir E:\LawVN-Lab\data\voice-samples`: mỗi model đo thời gian nạp, RTF từng file, đỉnh RSS tiến trình (psutil nếu có), CER/WER nếu cạnh file có `.txt` cùng tên (edit distance tự viết, không cần jiwer). Mỗi model chạy trong tiến trình con riêng để đo RAM sạch. Dừng nếu RAM hệ thống >85% trước khi nạp. Ghi `E:\LawVN-Lab\experiments\interview-demo\results\asr-bench-<ngày>.{json,md}`. Chỉ viết + test bằng model giả, KHÔNG chạy thật.
5. Test stub (model giả) cho 1–4; chạy `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`.

Tối đa 2 vòng tự sửa mỗi phần; phần kẹt ghi BLOCKED, làm tiếp phần khác.

Báo cáo `.pi/runs/V3-REPORT.md`: file đã đổi, cách xem transcript trên Langfuse, lệnh chuyển PhoWhisper và bench, kết quả pytest. Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
