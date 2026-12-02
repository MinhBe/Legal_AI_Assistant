# Tuyến LLM của interview demo

```text
Guard → retrieval (top-k) → Kaggle Unicorn ── thành công ──→ parser → kiểm citation
                            │
                            └─ không cấu hình / health fail / lỗi API → DAHL
                                                                         │
                                                                         └─ timeout / 402 / 5xx → Space 1.7B (1 lần)
                                                                                                    └─ lỗi → báo lỗi demo
```

Không gọi API DeepSeek trực tiếp (kể cả khi đặt cờ cho phép cũ). DAHL vẫn có thể phục vụ model tên DeepSeek
qua gateway của nó. Kaggle lỗi xác thực cũng chuyển sang DAHL; DAHL lỗi xác thực thì dừng như hợp đồng H1.
Không chuyển tuyến khi model trả sai định dạng/citation hoặc câu hỏi đã bị chặn/không có căn cứ. Một lần gọi dự phòng *cho mỗi lượt gọi LLM*;
agent soạn thảo có thể có nhiều lượt gọi công cụ và vẫn yêu cầu luật sư duyệt. Chưa xác minh chất lượng tool calling của 1.7B.

## Cấu hình tiến trình backend

| Biến | Giá trị |
|---|---|
| `DEMO_PRIMARY_LLM_URL` | Override URL HTTPS (có hoặc không có `/v1`); mặc định đọc URL tunnel từ file cấu hình sinh ở bước 3 |
| `DEMO_PRIMARY_LLM_MODEL` | Override tên model; mặc định `unicorn-r3` |
| `DEMO_PRIMARY_LLM_KEY_ENV` | **Tên** biến môi trường chứa khóa; mặc định `LAWVN_UNICORN_KEY` |
| `LAWVN_UNICORN_KEY` | Giá trị do secret manager cấp cho tiến trình backend, giống Kaggle Secret cùng tên; không cấp cho frontend |
| `DAHL_API_KEY` hoặc biến theo `CLOUD_LLM_API_KEY_ENV` | Cấp bằng secret phía server; giữ cơ chế DAHL hiện có |
| `CLOUD_LLM_MODEL` | Model DAHL; khi đo GLM đặt `zai-org/GLM-5.3-Flash` |
| `DEMO_FALLBACK_LLM_URL` | `https://<namespace>-<space>.hf.space/v1`; đo local: `http://127.0.0.1:7860/v1` |
| `DEMO_FALLBACK_LLM_MODEL` | `qwen3-vn-legal-1p7b` |
| `DEMO_FALLBACK_LLM_KEY_ENV` | **Tên** biến secret, ví dụ `LAWVN_SPACE_KEY` |
| `LAWVN_SPACE_KEY` | Cùng giá trị với `LLAMA_API_KEY` ở Space/llama-server; không cấp cho frontend |
| `DEMO_FALLBACK_ONLY` | `true` để bỏ qua cả Kaggle và DAHL khi đo Space; tắt hoặc bỏ biến để dùng thứ tự mặc định |

Khởi động lại backend khi đổi biến môi trường. Riêng file URL tunnel được đọc lại ở mỗi lần gọi LLM;
`GET /health` gửi khoá Unicorn, nhớ kết quả 30 giây theo URL và khoá (timeout 3 giây); gateway K2 báo riêng
`llm`, `asr`, `ocr`, nên media chưa sẵn sàng không chặn tuyến LLM. Nếu không cấu hình Space thì bỏ nấc đó;
cấu hình Space dở dang vẫn bị báo lỗi. Muốn Ollama, dùng `DEMO_LLM_LOCAL_ONLY=true` hoặc override developer;
Ollama không nằm trong chuỗi cloud.

Trace JSON và Langfuse ghi route cuối của node `answer`/`agent` bằng `llm_route=kaggle_unicorn|dahl|hf_space_1p7b`
và `llm_route_reason` (ví dụ `primary_healthy`, `kaggle_unicorn:unhealthy`, `kaggle_unicorn:timeout;dahl:503`).
Các span provider vẫn có `llm_fallback_reason` của H1 khi chuyển từ DAHL sang Space.
Không thêm các trường vào kết quả pháp lý. Unicorn/Space dùng request LLM không stream; Cloudflare Quick Tunnel không hỗ trợ SSE.
Gateway K2 chuyển tiếp từng chunk SSE trên loopback, nhưng không dùng SSE qua Quick Tunnel. Demo vẫn stream sự kiện node.
Server Unicorn tắt thinking và tách reasoning; backend dùng thêm `strip_think` trên nội dung trả về.

## Bật lại Kaggle trước buổi phỏng vấn (3 lệnh)

**Một lần trước khi chạy:** dùng password manager tạo 32 byte ngẫu nhiên (64 ký tự hex thường). Gắn secret `LAWVN_UNICORN_KEY`
cho notebook private trong Kaggle Secrets của `minhart`, đồng thời cấp cùng giá trị cho tiến trình demo và shell nhập log.
Không đưa khóa vào notebook, command line, log hay repo. Tạo thư mục `data/demo/kaggle/` nếu chưa có. Dùng CLI hỗ trợ
`kernels logs --follow`; xác nhận secret vẫn được gắn với phiên bản chạy trước khi chờ kết quả.

Từ repo root (PowerShell), Claude/Minh chạy:

```powershell
kaggle kernels push -p deploy/kaggle-unicorn --accelerator NvidiaTeslaT4
kaggle kernels logs minhart/lawvn-unicorn-serve --follow | Tee-Object -FilePath data/demo/kaggle/serve.log
.venv/Scripts/python.exe scripts/demo/kaggle_endpoint.py
```

Dừng **chỉ lệnh đọc log** bằng Ctrl+C sau khi `LAWVN_ENDPOINT ... features=llm,asr,ocr` xuất hiện.
Notebook in fingerprint 8 ký tự, **không** in khóa. Lệnh 3 xác thực fingerprint bằng biến môi trường rồi ghi URL/model
vào `data/demo/kaggle/endpoint.env` (không chứa khóa). Với Vercel/P1 dùng thêm `--sync-neon` khi đã cấu hình Neon
để cập nhật cùng URL cho LLM và ASR/OCR trong `agentic_demo.runtime_config`.
Không đặt override URL cũ khi dùng cơ chế này. Bỏ `DEMO_FALLBACK_ONLY`, `DEMO_LLM_LOCAL_ONLY` và override model khi thử Kaggle.
Gateway `127.0.0.1:8080` là đích duy nhất của tunnel; llama-server nghe riêng ở `127.0.0.1:8001`.
Gateway dùng cùng một Bearer cho `/v1/*`, `/asr`, `/ocr` và `/health`. Trước khi mở tunnel, notebook đo lần gọi đầu
cho từng tính năng (`LAWVN_BENCH feature=...`, latency và VRAM GPU 0 lấy mẫu mỗi 0,2 giây): một câu LLM,
WAV tone 440 Hz dài 1 giây (chỉ smoke ASR, không đo độ chính xác), và ảnh PIL có dòng chữ tiếng Việt (chỉ smoke OCR).
Media có thể tính cả thời gian tải/nạp model. Kiểm ba dòng benchmark và một trace `llm_route=kaggle_unicorn`
trước khi bắt đầu; nếu không lên, kiểm trace lý do rồi dùng DAHL/Space.

Notebook tự đóng gói `llama-server`, các `.so` của lần build và manifest tại `/kaggle/working/llama-bin/`.
K2 không thêm self-mount vào `kernel_sources` vì chưa xác minh Kaggle hỗ trợ; mặc định vẫn build.
Nếu gắn output trước bằng nguồn input riêng đã được duyệt (ví dụ dataset private giữ nguyên thư mục `llama-bin/`),
notebook chỉ tái dùng khi revision, cờ build, `nvcc --version`, SHA-256 từng file và kết quả `llama-server --version` khớp.
Xem `LAWVN_LLAMA_BUILD built|reused`; CUDA hệ thống vẫn do image cung cấp. Chỉ mount artifact tin cậy: manifest không phải chữ ký.
Sau khi sửa module nguồn, chạy `python deploy/kaggle-unicorn/sync_notebook.py` để nhúng lại trước khi upload notebook.

[Kaggle Notebooks](https://www.kaggle.com/docs/notebooks) không phải hosting: phiên GPU khoảng **≤12 giờ**,
GPU quota thường khoảng **30 giờ/tuần** (ước tính; xem quota thực tế của `minhart`). Notebook tự dừng sau khoảng 11,5 giờ
kể từ lúc bắt đầu, cấp URL [Quick Tunnel](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/)
mới mỗi lần chạy. Quick Tunnel là endpoint Internet công khai, không SLA; chỉ dùng dữ liệu demo đã được duyệt, không gửi hồ sơ thật.

**Đo Unicorn khi endpoint sống:** dùng cùng 10 ID holdout và quy trình bên dưới, nhưng giữ tuyến thường và chỉ tính là mẫu Unicorn
khi trace `answer` xác nhận `llm_route=kaggle_unicorn`. Ghi riêng các lần cache hit, fallback, bị guard chặn và không có hit;
đừng dùng các lần đó làm bằng chứng parser Unicorn. Lấy tốc độ/VRAM GPU từ `LAWVN_BENCH` trong log phiên đang chạy.

## Hạ tầng và tối ưu

- [CPU Basic](https://huggingface.co/docs/hub/spaces-overview): 2 vCPU, 16 GB, chi phí compute $0;
  Docker Space cần loại tài khoản/gói đủ điều kiện (tài khoản cá nhân cần PRO theo tài liệu hiện tại).
  Sau ~48 giờ không dùng Space ngủ; lần đầu có cold start. Mức 3–12 token/s CPU chỉ là ước tính chưa đo.
- [T4 small](https://huggingface.co/docs/hub/spaces-gpus): khoảng **$0.40/giờ**, cần image/flags CUDA thay vì Dockerfile CPU này.
  [ZeroGPU](https://huggingface.co/docs/hub/spaces-zerogpu) dùng quota dùng chung trên Gradio, có hạn mức/gói/credits;
  **không** đổi trực tiếp Docker Space này sang ZeroGPU. [Inference Endpoints](https://huggingface.co/docs/inference-endpoints/pricing)
  là triển khai trả phí theo instance; cân nhắc nếu cần độ sẵn sàng tốt hơn.
- Vercel chỉ host web/API hoặc proxy; không tải/trực tiếp chạy GGUF. Kiểm timeout proxy và chỉ gửi câu hỏi/căn cứ
  đã qua guard theo chính sách dữ liệu đã được duyệt. Không đưa secret vào bundle web.
- Q4_K_M, context 4096, cap sinh 384 token ở tuyến Space. Chỉ gửi căn cứ top-k; nếu prompt vượt context,
  giảm top-k/độ dài đoạn sau khi đo coverage, không bỏ trích dẫn để ép vừa context. Dùng cache câu trả lời đã verify
  có phân vùng và khóa theo corpus; prefix/prompt cache ở llama.cpp có ích khi nhiều request cùng prefix và giữ slot nóng.

## Cách đo lại 10 holdout

1. Smoke llama-server local bằng câu tiếng Việt và kiểm auth như [gói Space](../../deploy/hf-space-1p7b/README.md).
   Chốt corpus/index/prompt/guard cùng version. Từ `data/demo/corpus/eval.jsonl`, lọc `split=holdout`, sắp `eval_id`,
   dùng seed 42 lấy tám dòng có `expected_chunk_ids` và hai dòng không có; giữ nguyên 10 ID cho cả hai lượt.
   Không mặc định dòng trống là câu phải từ chối: đối chiếu nhãn và báo riêng nếu thiếu căn cứ chuẩn.
2. Dùng `app.agentic_demo.runtime.graphs().chat` trong hai tiến trình mới để không tái dùng cache kết quả:
   một tiến trình chỉ Space local (`DEMO_FALLBACK_ONLY=true`), một tiến trình chỉ DAHL GLM (bỏ cờ, ba biến Space
   và không cấp khóa Unicorn cho tiến trình đối chứng).
   Mỗi câu thread riêng; chỉ dùng tập đã được phép gửi DAHL. Warm-up/khởi động lạnh ghi riêng; không tính warm-up vào 10 câu.
3. Mỗi dòng ghi `eval_id`, status (`ok`/`insufficient_basis`/`blocked`/lỗi), latency wall clock,
   `citations_outside_basis` và số citation hợp lệ từ trace `answer`; báo overlap với `expected_chunk_ids` riêng,
   không đánh đồng citation hợp lệ với trả lời đúng. Ghi cả lượt không tới LLM (usage/throughput N/A).
   CPU decode dùng `predicted_n / (predicted_ms / 1000)` từ timing llama-server; nếu chỉ dùng completion tokens
   chia cho latency node thì gọi là tốc độ hiệu dụng, không so trực tiếp với decode. Báo median/p95 và tỷ lệ trên đủ 10 câu.
