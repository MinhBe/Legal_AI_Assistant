# K2 — Gộp ASR (PhoWhisper) + OCR (VietOCR) vào kernel Kaggle Unicorn, một tunnel, một khoá (Pi dev — KHÔNG push kernel)

Repo `lawvn-integrated`, nhánh `demo/interview-agentic`. Commit được (theo `.gitmessage`, dòng cuối `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`), KHÔNG push git, KHÔNG chạy lệnh `kaggle` (Claude push). KHÔNG đọc skill ngoài repo (Claude miễn). Job P1 đang sửa `backend/app/legal_b/*`, `backend/api/*`, `backend/vercel.json` — không sửa các file đó.

Lý do: HF yêu cầu PRO cho Space Docker, nên chuyển ASR/OCR sang GPU Kaggle đang chạy Unicorn.

## Nền
- `deploy/kaggle-unicorn/serve_unicorn.ipynb` + `kernel-metadata.json`: build llama.cpp CUDA (`-DGGML_CUDA_NO_VMM=ON`, ~31 phút), tải Unicorn-R3 Q4_K_M, `llama-server` 127.0.0.1:8000 với `LLAMA_API_KEY`, cloudflared quick tunnel, in `LAWVN_ENDPOINT url=… key_sha256=…`, khoá đọc từ dataset private `minhart/lawvn-unicorn-key` (`lawvn_unicorn.key`). Benchmark trước: 36,8 tok/s, VRAM ~6 GB/16 GB.
- Code ASR/OCR đã có: `deploy/hf-space-media/app.py`, `ocr_engine.py` (FastAPI `/asr`, `/ocr`, `/health`, khoá Bearer). Model ASR: repo HF public `minhbe/phowhisper-small-ct2`.

## Việc
1. Notebook: thêm gateway FastAPI (uvicorn) trên 127.0.0.1:8080 là đích duy nhất của tunnel: `/v1/*` proxy (stream được) sang llama-server (chuyển llama-server sang 8001), `/asr` + `/ocr` dùng code của `deploy/hf-space-media` (copy vào thư mục kernel hoặc nhúng), chạy trên **GPU** (faster-whisper `device="cuda"`, compute int8_float16; VietOCR/torch cuda nếu có, fallback CPU), `/health` tổng (llm/asr/ocr). Một khoá duy nhất (khoá Unicorn) cho mọi route, so sánh hằng thời gian. Giữ dòng `LAWVN_ENDPOINT` như cũ (thêm `features=llm,asr,ocr`).
2. Tái dùng bản build llama.cpp: cuối mỗi lần build, chép `llama-server` + thư viện cần vào `/kaggle/working/llama-bin/`; đầu notebook nếu có input từ output lần chạy trước (thêm `kernel_sources: ["minhart/lawvn-unicorn-serve"]` nếu Kaggle cho mount output của chính kernel; nếu không cho thì ghi rõ trong báo cáo và giữ build) thì dùng lại, bỏ qua build. Kiểm phiên bản/commit trùng trước khi dùng lại.
3. Benchmark trong notebook trước khi mở tunnel: 1 câu LLM, 1 file wav ngắn (tạo bằng gTTS? không — dùng file wav nhỏ đưa vào dataset key hoặc sinh tone; ghi rõ), 1 ảnh render chữ Việt bằng PIL → in `LAWVN_BENCH` cho từng phần + VRAM.
4. Client: `backend/app/agentic_demo/media_remote.py` hỗ trợ base URL = endpoint Kaggle (cùng `runtime_config`/endpoint.env như Unicorn) và khoá Unicorn; test stub.
5. Cập nhật `docs/interview-demo/llm-routing.md` + `docs/deploy/hf-space-media.md` (ghi HF Space cần PRO, đường thay thế Kaggle).

File < 250 dòng mỗi file Python mới; notebook giữ gọn. Test: pytest cho gateway (stub llama-server và model), client. Tối đa 2 vòng tự sửa.

Báo cáo `.pi/runs/K2-REPORT.md` (commit, cách Claude push, điều kiện tái dùng build). Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
