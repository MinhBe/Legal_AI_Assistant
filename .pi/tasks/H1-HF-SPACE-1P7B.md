# H1 — Model pháp luật tiếng Việt 1.7B trên Hugging Face Space CPU miễn phí, làm dự phòng sau DAHL (Pi dev)

Repo `lawvn-integrated`, nhánh `demo/interview-agentic`. KHÔNG commit/push repo dự án. KHÔNG đẩy gì lên Hugging Face (Claude làm sau khi có token của Minh). Python `.venv/Scripts/python.exe`. Job khác (G3C) đang sửa `runner.py`, `server.py`, static runner — tránh các file đó. Chỉ sửa `backend/app/agentic_demo/llm.py` ở mức tối thiểu.

## Mục tiêu
Model: `thangvip/qwen3-1.7b-vietnamese-legal-grpo-phase-2` (Qwen3 1.7B, GRPO pháp luật VN). Chạy trên HF Space **CPU basic miễn phí** (2 vCPU, 16 GB RAM) với API kiểu OpenAI, rồi demo dùng theo thứ tự **DAHL → Space 1.7B** (không bao giờ DeepSeek trực tiếp), có trace Langfuse như tuyến chính.

## Việc
1. **GGUF**: kiểm tra trên HF đã có bản GGUF của model này chưa (tìm repo cùng tên + `-GGUF`, không tải model khác loại). Nếu chưa: script `deploy/hf-space-1p7b/convert_gguf.md` + `convert_gguf.ps1` hướng dẫn convert Q4_K_M bằng `llama.cpp` (convert_hf_to_gguf.py + llama-quantize), chạy được trên Kaggle CPU hoặc máy local; ghi dung lượng ước tính (~1,1 GB). Nếu máy local đủ (tải ~3,5 GB safetensors vào `E:\LawVN-Lab\models\`, RAM < 85%) thì tự convert và kiểm `llama-server` local trả lời 1 câu tiếng Việt; không đủ thì BLOCKED phần này và làm tiếp.
2. **Space** trong `deploy/hf-space-1p7b/`: `Dockerfile` (image llama.cpp server chính thức, CPU), `README.md` có front-matter Space (`sdk: docker`, `app_port`), tải GGUF lúc build hoặc từ repo model riêng, `--ctx-size 4096 --threads 2 --parallel 1`, bật API key bằng secret Space (`--api-key` từ biến môi trường), endpoint `/v1/chat/completions`, `/health`. Ghi rõ giới hạn: CPU basic ngủ sau 48 giờ không dùng, khởi động lạnh, tốc độ ước tính token/s.
3. **Demo**: `llm.py` thêm tuyến dự phòng `DEMO_FALLBACK_LLM_URL` + `DEMO_FALLBACK_LLM_MODEL` + key từ biến `DEMO_FALLBACK_LLM_KEY_ENV` (tên biến). Khi DAHL lỗi (timeout/402/5xx) thì gọi fallback một lần; trace/metadata ghi `llm_route=dahl|hf_space_1p7b`, lý do fallback. Qwen3 có thinking: tắt hoặc bỏ phần `<think>` khỏi câu trả lời (tái dùng `strip_think`). Parser hiện có (JSON / answer-citations / markdown có [chunk_id]) phải đọc được output model này — đo trên 10 câu holdout bằng llama-server local nếu có ở mục 1.
4. **Đo** (nếu chạy local được): 10 câu holdout qua graph với `DEMO_FALLBACK_ONLY=true` → tỉ lệ ok/insufficient, citation hợp lệ, latency, tokens/s CPU; so với DAHL GLM trên cùng 10 câu.
5. Tài liệu `docs/interview-demo/llm-routing.md`: sơ đồ tuyến (DAHL → Space 1.7B → báo lỗi), chi phí: miễn phí (CPU basic) vs trả phí (HF ZeroGPU/GPU T4 small ~$0.40/h, Inference Endpoints), Vercel chỉ host web/API (không chạy model), cách tối ưu: GGUF Q4, context ngắn (chỉ căn cứ top-k), cache câu trả lời + prompt cache, giới hạn max_tokens.

## Ràng buộc
Được cài: `huggingface_hub` (nếu thiếu), llama.cpp bản prebuilt Windows (tải release chính thức vào `E:\LawVN-Lab\apps\llama.cpp\`, ghi version). Không in/ghi token. Test stub: chuỗi fallback, không bao giờ chọn host deepseek.com, strip think. `cd backend && ../.venv/Scripts/python.exe -m pytest -q -m "not llm" tests/test_agentic_demo_*.py`. File < 250 dòng. Tối đa 2 vòng tự sửa mỗi phần.

Báo cáo `.pi/runs/H1-REPORT.md` (bảng đo, lệnh deploy Space cần token, cấu hình demo). Dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
