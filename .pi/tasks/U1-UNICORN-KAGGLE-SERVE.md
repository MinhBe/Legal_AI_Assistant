# U1 — Chạy Unicorn-R3 8B (Q4) trên GPU Kaggle làm LLM chính của demo, thay DAHL (Pi dev)

Repo `lawvn-integrated`, nhánh `demo/interview-agentic`. KHÔNG commit/push. KHÔNG tự chạy lệnh `kaggle` (Claude push kernel). Job khác đang sửa `runner.py`/`server.py`/static (G3C) và `llm.py` (H1: thêm tuyến fallback Space 1.7B) — phối hợp: `llm.py` chỉ thêm khối nhỏ, đọc kỹ bản hiện tại trước khi sửa, không xoá code của job khác.

## Mục tiêu
Minh muốn bỏ phụ thuộc API DAHL: model `unicorn-team/Unicorn-R3` (8B; tìm bản GGUF Q4_K_M chính thức hoặc cộng đồng uy tín trên HF; nếu chỉ có safetensors thì dùng vLLM/transformers 4-bit — chọn cách chạy được trên 1×T4 16 GB và ghi lý do) chạy trên **Kaggle GPU T4 (tài khoản minhart)** như một server OpenAI-compatible, demo gọi qua tunnel. Thứ tự tuyến LLM của demo: **Kaggle Unicorn → DAHL → Space 1.7B** (không bao giờ DeepSeek trực tiếp).

## Việc
1. `deploy/kaggle-unicorn/serve_unicorn.ipynb` + `kernel-metadata.json` (id `minhart/lawvn-unicorn-serve`, private, GPU, internet on): cài llama.cpp CUDA (prebuilt wheel `llama-cpp-python[server]` CUDA hoặc build nhanh) hoặc vLLM; tải model; chạy server `127.0.0.1:8000` với `--api-key` sinh ngẫu nhiên trong notebook; mở tunnel ra Internet không cần tài khoản (cloudflared quick tunnel `trycloudflare.com`); **in ra log một dòng duy nhất dạng** `LAWVN_ENDPOINT url=<https://...> key_sha256=<8 ký tự đầu sha256 key>` và in key ra log ĐÚNG MỘT LẦN trên dòng `LAWVN_KEY <key>` (log kernel private của Minh; Claude đọc bằng `kaggle kernels logs`). Giữ kernel sống ~11,5 giờ (vòng lặp health check mỗi 60 s, tự restart server nếu chết), rồi thoát gọn.
2. Benchmark ngay trong notebook trước khi mở tunnel: 1 câu tiếng Việt, tokens/s, VRAM; ghi vào log.
3. `scripts/demo/kaggle_endpoint.py`: đọc output `kaggle kernels logs minhart/lawvn-unicorn-serve` (do Claude chạy và lưu vào file `data/demo/kaggle/serve.log`), trích url/key → ghi `data/demo/kaggle/endpoint.env` (gitignore; KHÔNG in key ra stdout) để server demo nạp.
4. `llm.py`: tuyến chính `DEMO_PRIMARY_LLM_URL` + `DEMO_PRIMARY_LLM_MODEL` + key đọc từ file `data/demo/kaggle/endpoint.env` (hoặc biến `DEMO_PRIMARY_LLM_KEY_ENV`); kiểm health trước khi dùng (cache 60 s); lỗi/timeout thì rơi DAHL → Space. Metadata/trace Langfuse ghi `llm_route=kaggle_unicorn|dahl|hf_space_1p7b` + lý do. Unicorn-R3 có thể sinh phần suy luận — bỏ khỏi câu trả lời (tái dùng `strip_think`), parser hiện có phải đọc được (đo trên 10 câu khi endpoint sống).
5. Tài liệu `docs/interview-demo/llm-routing.md` (tạo hoặc bổ sung nếu H1 đã tạo): giới hạn Kaggle (phiên ≤ 12 giờ, quota GPU ~30 giờ/tuần, không phải hosting, URL tunnel đổi mỗi lần), **cách bật lại trước buổi phỏng vấn** (3 lệnh), fallback.
6. Test stub: thứ tự tuyến, health-cache, parse log endpoint, strip think, không bao giờ host deepseek.com.

## Ràng buộc
Không cài thêm gì trên máy local ngoài thư viện Python nhỏ nếu thật cần. File < 250 dòng. `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`. Tối đa 2 vòng tự sửa mỗi phần.

Báo cáo `.pi/runs/U1-REPORT.md` (model/format chọn + lý do, lệnh push/đọc log Claude cần chạy, cấu hình demo). Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
