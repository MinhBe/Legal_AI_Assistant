# K1 — Chuẩn bị fine-tune Qwen2.5-7B QLoRA trên Kaggle với dữ liệu V7 + so sánh gốc/fine-tune (Pi dev)

Repo `lawvn-integrated`, nhánh `demo/interview-agentic`. KHÔNG commit/push. KHÔNG đẩy gì lên Kaggle/Internet (Claude hỏi Minh trước khi chạy kernel). Python `.venv/Scripts/python.exe`. Chỉ chuẩn bị file local.

## Bối cảnh (đã đo trước đây, xem `finetune/README.md`, `finetune/*.py`)
- v1 (Unsloth QLoRA trên Kaggle, 2×T4): eval 55 câu, base 69,1% citation hit vs v1a 63,6% (v1b 16,4%, JSON hỏng 44%). Fine-tune TỆ HƠN base. Bản sao kết quả cũ: `data/demo/ft_v1/` (Claude đã copy `eval_summary.json`, `r_v1a.json`, `r_v1b.json`, `lawvn-eval-v1.log`).
- Bài học cần giải quyết ở v2: format train phải trùng format suy luận của graph (prompt `lawvn-demo-chat`, căn cứ JSON, output JSON answer+citations chunk_id); dữ liệu phải có ví dụ TỪ CHỐI; tách train/holdout theo split của V7, không rò rỉ.

## Việc
1. `finetune/v2/build_sft.py`: từ `data/demo/input/` (LEGAL_QA, TRAINING_STAGING, EVALUATION_DATASET split train) + truy xuất hybrid hiện có (chạy local, lưu căn cứ top-k vào dữ liệu để Kaggle không cần Qdrant) → `messages` đúng chat template với system prompt của demo; gồm ca trả lời (citations là chunk_id thật trong căn cứ) và ca từ chối (căn cứ không liên quan). Báo cáo số mẫu, tỉ lệ từ chối, độ dài token. Không dùng câu holdout.
2. `finetune/v2/build_eval.py`: 120 câu holdout (seed cố định) + căn cứ đã truy xuất sẵn → `eval_holdout.jsonl`.
3. `finetune/v2/kaggle_qlora_v2.ipynb` (Unsloth, Qwen2.5-7B-Instruct 4-bit, LoRA r=16, 1–2 epoch, max_seq 2048, chỉ train phần assistant), log loss; lưu adapter; export GGUF Q4_K_M cho Ollama (tái dùng `finetune/export_gguf.py`).
4. `finetune/v2/kaggle_eval_v2.ipynb`: chạy cùng 120 câu cho base và v2 (vLLM hoặc transformers 4-bit trên GPU Kaggle), chấm bằng đúng hàm `verify`/parser của demo (copy logic tối thiểu vào notebook): citation hợp lệ, từ chối đúng, token F1 với đáp án tham chiếu, JSON hợp lệ, latency. Xuất `eval_v2_summary.json` + 5 ví dụ cạnh nhau.
5. `finetune/v2/kaggle_dataset/`: thư mục dữ liệu + `dataset-metadata.json` (private, tên `lawvn-v7-sft`) sẵn để `kaggle datasets create`; `kernel-metadata.json` cho 2 notebook (GPU T4, internet bật để tải model, private). KHÔNG chạy lệnh kaggle.
6. `finetune/v2/README.md`: các bước chạy (lệnh kaggle Minh/Claude sẽ chạy), thời gian/GPU ước tính, cách tải GGUF về và `ollama create lawvn-v2`, cách bật `model=finetuned` trong demo, và mục "Vì sao v1 kém base và v2 sửa gì" (để trả lời phỏng vấn trung thực).

## Ràng buộc
Không cài gì mới trên máy (trừ khi cần `nbformat` để sinh notebook). File script < 250 dòng. Test nhỏ: build_sft không chứa câu holdout, ca từ chối có citations rỗng, mọi citation nằm trong căn cứ. Tối đa 2 vòng tự sửa.

Báo cáo `.pi/runs/K1-REPORT.md`; dòng cuối `STATUS: DONE|PARTIAL|BLOCKED <lý do>`.
