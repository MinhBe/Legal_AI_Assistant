---
title: LawVN Legal Qwen3 1.7B
sdk: docker
app_port: 7860
---

# LawVN 1.7B — API dự phòng

Model: GGUF Q4_K_M của [`thangvip/qwen3-1.7b-vietnamese-legal-grpo-phase-2`](https://huggingface.co/thangvip/qwen3-1.7b-vietnamese-legal-grpo-phase-2).
CPU Basic: 2 vCPU, 16 GB RAM, phần compute $0. Theo [chính sách hiện tại](https://huggingface.co/docs/hub/spaces-overview),
tạo Docker Space cần gói trả phí đủ điều kiện. Space CPU Basic ngủ sau
[khoảng 48 giờ không dùng](https://huggingface.co/docs/hub/spaces-gpus#sleep-time);
request đầu tiên có thể phải đợi đánh thức và nạp model hoặc nhận lỗi tạm thời. Ước tính để lập kế hoạch:
**3–12 token/s** khi sinh trên 2 vCPU, chưa đo; xử lý prompt, hàng đợi và khởi động lạnh tính riêng.

## Cấu hình Space

- Chọn Docker SDK + CPU Basic. Chỉ đưa `Dockerfile` và `README.md` này lên root Space.
- Đặt **Variables** `MODEL_REPO` (repo GGUF công khai riêng, `namespace/name`), `MODEL_REVISION`
  (SHA commit 40 ký tự của chính repo GGUF) và `MODEL_SHA256` (checksum 64 ký tự của file
  `model-Q4_K_M.gguf`). Build tải file theo revision và kiểm SHA-256. Giữ nguồn, revision gốc và license
  Apache-2.0 trong model card của bản chuyển đổi. Không tải bản Qwen/GRPO khác thay thế.
- Đặt **Secret** `LLAMA_API_KEY` (một key riêng cho API). llama-server đọc biến này như `--api-key`;
  container không khởi động nếu thiếu. Không dùng Hugging Face token làm API key.
- Image chính thức llama.cpp CPU `server` được ghim digest (b12888). Context 4096,
  2 threads, 1 slot; tắt thinking; alias API `qwen3-vn-legal-1p7b`.

## Kiểm tra API

- `GET /health`: không cần key; đợi HTTP 200 (503 khi model đang tải).
- `POST /v1/chat/completions`: Bearer key; dùng model alias trên. Kiểm HTTP 401 khi thiếu key sau khi healthy.
- Từ PowerShell, khi `LLAMA_API_KEY` đã được cấp vào tiến trình (chỉ dùng dữ liệu smoke không nhạy cảm):

  ```powershell
  $base = 'https://<namespace>-<space>.hf.space'
  Invoke-RestMethod "$base/health"
  $headers = @{ Authorization = "Bearer $env:LLAMA_API_KEY" }
  $body = @{ model = 'qwen3-vn-legal-1p7b'; max_tokens = 64; temperature = 0;
             messages = @(@{role = 'user'; content = 'Hãy chào tôi bằng một câu tiếng Việt.'}) } |
    ConvertTo-Json -Depth 5
  (Invoke-RestMethod "$base/v1/chat/completions" -Method Post -Headers $headers `
    -ContentType 'application/json; charset=utf-8' -Body $body).choices[0].message.content
  ```

Đổi `$base` thành `http://127.0.0.1:7860` khi smoke local. Model và bản lượng tử hóa chưa được duyệt về
chất lượng pháp lý; không dùng endpoint làm dịch vụ tư vấn độc lập.
