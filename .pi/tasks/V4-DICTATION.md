# V4 — Đọc chính tả cho cả 3 vai, real time theo đoạn (Pi dev)

Worktree hiện tại, nhánh `demo/voice-ocr` (V3 đã commit 26ea4ef, đọc `.pi/runs/V3-REPORT.md`). KHÔNG commit/push, không đụng `E:\LawVN-Lab\source\lawvn-integrated`. KHÔNG khởi động/dừng server 9000/8011 (Claude làm). Không tải model, không cài gói mới. RAM máy ≤85%: test chỉ dùng model giả, trừ bước 5.

Mục tiêu của Minh: user, luật sư, admin bấm nút mic và nói thay vì gõ. Tốt nhất là real time (nói đến đâu ra chữ đến đó); nếu không thì nói xong mới ra chữ. Ngoài ra vẫn đính kèm được file ghi âm. UI chính Minh tự làm; chỉ cần API + trang thử tối giản.

Model: `E:\LawVN-Lab\models\phowhisper-small-ct2` (PhoWhisper-small CT2 int8, đã có) cho tiếng Việt; `small` (faster-whisper, đã cache) cho tiếng nước ngoài.

1. **Chọn model theo ngôn ngữ**: `DEMO_ASR_MODEL_VI` (mặc định thư mục PhoWhisper ở trên nếu tồn tại, không thì `small`) và `DEMO_ASR_MODEL_OTHER` (mặc định `small`). Request có tham số `lang=vi|en|auto` (mặc định `vi`). `auto`: dò bằng model `small` chỉ khi đã nạp, nếu không thì coi là `vi`. Model nạp lười, cache theo tên; model ít dùng giải phóng sau 10 phút rảnh. Giữ khoá để không chạy 2 lượt ASR cùng lúc.
2. **`POST /api/demo/asr`** (multipart audio, mọi vai qua `X-Demo-Role` như các route khác): chỉ chép lời, KHÔNG chạy graph. Trả `{text, language, model, duration_s, elapsed_ms}`, `text` là bản ĐÃ che PII (`mask_spoken` + guard), để đổ vào ô nhập cho người dùng sửa rồi gửi như chat chữ. Langfuse: một trace `asr` tag `variant=voice` có metadata giống span asr của V3.
3. **Real time `WS /api/demo/asr/stream`**: client gửi khung PCM 16 kHz mono int16 (hoặc webm/opus chunk nếu dễ hơn — chọn một, ghi rõ), server cứ ~1,5 s âm thanh mới thì chép lại cửa sổ cuối (tối đa ~20 s), gửi `{"type":"partial","text":...}`; khi VAD thấy im lặng ≥0,8 s thì chốt câu `{"type":"final","text":...}` và cắt bộ đệm. Client gửi `{"type":"stop"}` → server chép phần còn lại, gửi final cuối rồi đóng. Mọi text gửi ra đều đã che PII. Giới hạn 120 s/phiên, 1 phiên ASR cùng lúc (phiên thứ 2 nhận lỗi bận). Nếu PhoWhisper quá chậm (RTF > 0,6) thì partial dùng `beam_size=1`, final dùng `beam_size=2`.
4. **Trang thử tối giản** `static/voice.html` (đã có): thêm ô nhập + nút mic: bấm → stream WS, chữ partial hiện mờ, final hiện rõ trong ô nhập; bấm lại → stop; có nút "Gửi" gửi như chat chữ. Fallback nếu WS lỗi: ghi xong POST `/api/demo/asr`. Nút đính kèm file ghi âm giữ như cũ (`/chat/audio`). Chọn vai bằng dropdown user/lawyer/admin. Bắt mic bằng AudioWorklet → resample 16 kHz.
5. **Đo thật (một lần, ở cuối)**: tạo 3 WAV bằng SAPI tiếng Anh (giọng có sẵn trên máy, chỉ để đo tốc độ/RAM, không đo độ đúng tiếng Việt). Chạy `scripts/demo/bench_asr.py --models 'small,E:\LawVN-Lab\models\phowhisper-small-ct2'` trên chúng nếu RAM trước khi chạy <80%. Ghi RTF, thời gian nạp, đỉnh RSS từng model. Đo thêm độ trễ partial của WS bằng một client Python phát lại WAV theo thời gian thực.
6. Test stub (model giả) cho 1–4; chạy `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`.

Cập nhật `scripts/demo/start_voice_demo.ps1`: đặt mặc định `DEMO_ASR_MODEL_VI`/`DEMO_ASR_MODEL_OTHER` như trên (không ghi đè nếu đã có).

Tối đa 2 vòng tự sửa mỗi phần; phần kẹt ghi BLOCKED, làm tiếp phần khác.

Báo cáo `.pi/runs/V4-REPORT.md`: file đã đổi, giao thức WS (ví dụ khung), bảng bench (RTF/nạp/RSS) và độ trễ partial, kết quả pytest, cách Minh gắn vào UI riêng (3–5 dòng). Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
