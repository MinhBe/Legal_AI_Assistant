# K1 — LawVN v2: QLoRA và đối chứng base

**Chỉ chuẩn bị local.** Chưa có adapter, GGUF hay điểm v2 đo trên GPU. Dữ liệu V7 là `STAGING_NOT_GOLD_APPROVED` — không dùng làm tư vấn pháp lý đã duyệt. Minh duyệt quyền chia sẻ, riêng tư và nội dung trước khi upload/chạy Kaggle, kể cả khi để private.

## 1. Dữ liệu và kiểm chứng local

Chạy từ gốc repo bằng môi trường có sẵn; không cài thêm, không cần API/LLM. Hai builder nhân bản Qdrant local vào thư mục tạm dưới `data/demo/`, kiểm manifest E5/ID và xóa bản sao sau khi dùng. Không dùng cấu hình Qdrant remote hoặc Langfuse remote.

```powershell
.venv/Scripts/python.exe -B -X utf8 finetune/v2/build_sft.py
.venv/Scripts/python.exe -B -X utf8 finetune/v2/build_eval.py
.venv/Scripts/python.exe -B -X utf8 finetune/v2/make_notebooks.py
.venv/Scripts/python.exe -B -X utf8 -m unittest discover -s finetune/v2 -p test_k1.py -v
```

- **Train:** `finetune/v2/kaggle_dataset/sft_train.jsonl`. `LEGAL_QA` chỉ lấy các ID được `TRAINING_STAGING` cấp split `train`; `EVALUATION_DATASET` cũng chỉ lấy `train`. Chặn giao với toàn bộ eval non-train bằng ID, V7 fingerprint/group, câu chuẩn hóa và câu compact, kể cả biến thể `origin_rows`. Đây không phải phép chứng minh mọi paraphrase đều độc lập. Căn cứ luật có thể dùng chung giữa hai split; câu hỏi/nhãn holdout không được dùng để tạo mẫu train.
- **Prompt:** dùng bản local của `lawvn-demo-chat`, câu compact qua guard, top 6 **E5 + BM25/RRF** với ngưỡng `0.022`, rồi đúng `Căn cứ (JSON)` của graph. Nếu demo đang trỏ Langfuse tới prompt khác, phải đối chiếu trước khi so với phép đo này. Căn cứ được đóng băng trong JSONL, vì retriever temporal `current` phụ thuộc ngày chạy. Báo cáo build lưu SHA corpus/model E5 và tham số truy xuất.
- **Nhãn SFT:** ca trả lời lấy đáp án V7 và chỉ gắn `chunk_id` vừa khớp nhãn V7 vừa nằm trong top-k đã lọc, không đưa căn cứ theo nhãn vào prompt. Có ID đúng không có nghĩa mọi ý được chứng minh. Ca từ chối gồm nhãn V7 không có chunk dương trong prompt và đối chứng đổi sang căn cứ top-k của một câu train khác (khác văn bản/ID, ít từ chung; chưa duyệt tay). Không gán nhãn từ chối chỉ vì truy xuất trượt. Các ca từ chối có `citations: []`.
- **Holdout:** `data/demo/ft_v2_holdout/eval_holdout.jsonl`; seed 42, 120 câu V7 holdout đủ nhãn, 90 trả lời và 30 từ chối. Không chọn theo kết quả retrieval, không loại retrieval miss. Không mount tập này vào notebook train, không dùng để chọn epoch/chỉnh prompt.
- **Độ dài:** `sft_stats.json` và `eval_stats.json` mặc định đếm xấp xỉ bằng tokenizer E5 có sẵn. Thêm `--tokenizer-dir <thư-mục-tokenizer-Qwen-local>` nếu có tokenizer Qwen2.5 đã tải từ trước. Notebook train tính lại bằng tokenizer thật, ghi các mẫu bỏ vì vượt 2048 và giữ nguyên toàn bộ prompt/đáp án ở những mẫu được dùng.

## 2. Kaggle — chỉ chạy sau khi Minh duyệt

1. Điền `YOUR_KAGGLE_USERNAME` vào 4 file metadata (hai dataset, hai kernel); không đưa thông tin đăng nhập vào repo. Upload **hai dataset private tách biệt**. Kiểm tra lại visibility và đúng phiên bản nguồn trong Kaggle. `other` trong metadata không thay cho xác nhận quyền chia sẻ.
2. Hai thư mục `kaggle_train/` và `kaggle_eval/` là gói cho CLI; mỗi gói có notebook trùng bản ở `finetune/v2/`. Nếu Kaggle mount theo `/kaggle/input/datasets/<owner>/…` hoặc `/kaggle/input/notebooks/<owner>/…`, cập nhật `TRAIN`, `HOLDOUT` và `TRAIN_RUN` trong cell đầu của bản notebook được push. Train chỉ mount `lawvn-v7-sft`; eval chỉ mount `lawvn-v7-holdout` và **output private** của lần train đã chốt.
3. Cấu hình kernel private, Internet on để cài gói/tải model, GPU **Tesla T4**. Chọn T4 bằng CLI flag (kiểm tra `kaggle kernels push --help` của bản CLI đang dùng) hoặc chọn T4 trong Settings của Kaggle trước khi chạy. Nếu profile cấp 2×T4, notebook chỉ dùng GPU 0, không chạy DDP. Kiểm tra output train trước khi push eval.

Ví dụ các lệnh **Minh/Claude chạy sau duyệt**, từ gốc repo (thay `TEN_TAI_KHOAN`):

```powershell
kaggle datasets create -p finetune/v2/kaggle_dataset
kaggle datasets create -p data/demo/ft_v2_holdout
kaggle kernels push -p finetune/v2/kaggle_train --accelerator NvidiaTeslaT4
kaggle kernels status TEN_TAI_KHOAN/lawvn-qlora-v2
# Sau khi train thành công và đã xác nhận đúng kernel/version đầu vào:
kaggle kernels push -p finetune/v2/kaggle_eval --accelerator NvidiaTeslaT4
kaggle kernels status TEN_TAI_KHOAN/lawvn-eval-v2
kaggle kernels output TEN_TAI_KHOAN/lawvn-qlora-v2 -p data/demo/ft_v2_runs/train
kaggle kernels output TEN_TAI_KHOAN/lawvn-eval-v2 -p data/demo/ft_v2_runs/eval
```

Không thêm `--public`. **Ước tính, chưa benchmark:** 1×T4 16 GiB, train 15–60 phút/epoch, cài/tải và export thêm 30–90 phút, eval 30–120 phút (240 lần sinh, tối đa 512 token/lần). Dự phòng ít nhất khoảng 30–40 GB cho bước merge/quantize trong `/tmp`; file Q4_K_M cuối khoảng 4–5 GB. Các số phụ thuộc mạng, log loss, tốc độ sinh và ảnh hệ thống Kaggle; xem `train_v2_metrics.json` và `eval_v2_summary.json` để thay ước tính bằng số đo.

### Train, export và đọc phép đo

- Unsloth + `unsloth/Qwen2.5-7B-Instruct-bnb-4bit`, LoRA `r=16`, 1 epoch mặc định (chỉ cấu hình 1 hoặc 2), tối đa 2048 token. Loss chỉ trên nội dung assistant và EOS; system/user/header/padding được mask `-100`. Lưu `lora/`, loss history, Qwen token stats, SHA dữ liệu, revision model và phiên bản thư viện. Notebook gọi bản sao nguyên văn `finetune/export_gguf.py`, kiểm tên tệp Q4_K_M và đổi `FROM` thành đường dẫn tương đối để mang về máy khác.
- Eval nạp **cùng revision 4-bit**, gắn adapter rồi bật/tắt trên cùng model. Giữ nguyên prompt, căn cứ, greedy decoding và giới hạn sinh cho cả hai; đảo thứ tự chạy và warm-up từng mode. Parser/`verify` là snapshot từ demo, không tính telemetry. `eval_v2_summary.json` có số liệu và năm ví dụ ghép cặp (3 trả lời + 2 từ chối); `eval_v2_rows.json` có điểm từng ca.
- Đọc riêng: JSON thô đúng schema vs parser nới lỏng; citation qua `verify` vs có giao nhãn chunk; từ chối rõ ràng (`citations: []` + cụm từ chỉ đủ/thiếu căn cứ) vs fallback từ `verify` (có thể do JSON hỏng). Token F1 chỉ đo trùng từ, không đo đúng luật. Latency là thời gian GPU sinh, không phải thời gian request của graph. Không kết luận v2 thắng nếu chưa kiểm đối chứng, lỗi từ chối giả, ổn định sau xuất GGUF và rà soát ví dụ pháp lý.

## 3. Ollama và `model=finetuned`

Giữ cả `Modelfile` và `.gguf` trong cùng thư mục tải về:

```powershell
ollama create lawvn-v2 -f data/demo/ft_v2_runs/train/gguf/Modelfile
ollama show lawvn-v2
```

Demo hiện ánh xạ `finetuned` → `lawvn-v1a:latest`; `ollama create lawvn-v2` **không tự đổi** ánh xạ. Để thử không sửa backend, khởi động demo riêng với `DEMO_LLM_LOCAL_ONLY=true`, `LOCAL_MODEL=lawvn-v2`, bỏ `DEMO_LLM_MODEL_OVERRIDE` và không gửi tham số `model`. Để bật đúng selector `model=finetuned` cho v2, nhờ job backend sau khi Minh duyệt trỏ `LOCAL_MODELS['finetuned']` sang `lawvn-v2`, cập nhật nhãn UI và khởi động lại tiến trình demo. Developer chọn query `?model=finetuned` hoặc trường JSON `model: "finetuned"` ở chat. Không ghi đè tag v1a trên máy dùng chung.

## Vì sao v1 kém base và v2 sửa gì

- **Đã ghi nhận:** phép đo lịch sử 55 câu: base citation hit 69,1% (số trong hợp đồng K1), v1a 63,6%, v1b 16,4%; v1b JSON hợp lệ 56,4% (≈43,6% hỏng), v1a 100% theo `data/demo/ft_v1/eval_summary.json`. Không so trực tiếp các % này với holdout 120 câu hoặc với metric `strict_json` mới.
- **Suy luận, không phải nguyên nhân đã chứng minh:** nạp SFT v1 bằng `apply_chat_template` không đảm bảo prompt/căn cứ/đầu ra bên trong giống graph. Code `finetune/train.py` dựng cả chuỗi `text`, không chỉ ra mask assistant. Tập ca thiếu căn cứ và tính độc lập của holdout v1 chưa được xác minh. Không thể quy toàn bộ chênh lệch cho format, rank hay số epoch.
- **V2 sửa thiết kế:** cùng prompt/căn cứ thực tế, chỉ supervise assistant, bổ sung từ chối, cô lập split và cố định dữ liệu/setting giữa hai mô hình. Đây là cách kiểm lại giả thuyết, không phải lời hứa v2 thắng base.
