# Chuyển model pháp luật 1.7B sang GGUF Q4_K_M

Chỉ dùng `thangvip/qwen3-1.7b-vietnamese-legal-grpo-phase-2`, revision
`b270ee9f3c8ea72cea9ff0f82ece6b40bb8b67a8` (Apache-2.0). Không thay bằng bản Qwen gốc hay bản GRPO phase khác.
Q4_K_M **ước tính** ~1,1 GB; safetensors ~3,5 GB; F16 trung gian ~3,5 GB. Dự trù ít nhất 15 GB trống
cho tải, tệp trung gian và cache; giữ RAM dưới 85% trong khi chạy. Nếu thiếu headroom, dùng Kaggle CPU.

## Windows local

1. Từ [release b12900 chính thức](https://github.com/ggml-org/llama.cpp/releases/tag/b12900), giải nén
   `llama-b12900-bin-win-cpu-x64.zip` vào `E:\LawVN-Lab\apps\llama.cpp\b12900\bin` và
   source archive cùng tag vào `E:\LawVN-Lab\apps\llama.cpp\b12900\src` (thư mục có `convert_hf_to_gguf.py`).
   Xác nhận `llama-server.exe --version`. Dùng Python có đủ deps converter; nếu thiếu deps,
   chuẩn bị môi trường chuyển đổi riêng theo file `requirements/requirements-convert_hf_to_gguf.txt`
   của release, hoặc dùng notebook Kaggle dưới đây. Không cập nhật deps của app để convert.
2. Từ PowerShell ở repo:

   ```powershell
   .\deploy\hf-space-1p7b\convert_gguf.ps1 `
     -LlamaSource 'E:\LawVN-Lab\apps\llama.cpp\b12900\src' `
     -LlamaBin 'E:\LawVN-Lab\apps\llama.cpp\b12900\bin'
   ```

   Truyền `-Python` nếu dùng Python khác. Script kiểm RAM trước mỗi giai đoạn,
   không giám sát peak liên tục; theo dõi Task Manager. Giữ lại SHA-256 và kích thước đầu ra để deploy.
3. Đặt `LLAMA_API_KEY` trong môi trường tiến trình (không gõ giá trị vào lệnh hoặc lịch sử shell), rồi chạy từ PowerShell:

   ```powershell
   & 'E:\LawVN-Lab\apps\llama.cpp\b12900\bin\llama-server.exe' `
     -m 'E:\LawVN-Lab\models\qwen3-1.7b-vietnamese-legal-grpo-phase-2\model-Q4_K_M.gguf' `
     --alias qwen3-vn-legal-1p7b --host 127.0.0.1 --port 7860 --ctx-size 4096 `
     --threads 2 --parallel 1 --jinja --reasoning off
   ```

   Smoke API theo `README.md`, thay URL bằng `http://127.0.0.1:7860`. Đây chỉ là kiểm tra
   tải model, xác thực và sinh tiếng Việt; không xác nhận chất lượng pháp lý.

## Kaggle CPU (Internet bật)

Chạy cell `%%bash`; tải file đầu ra từ Output sau khi notebook hoàn thành. Không tự xuất bản model.

```bash
set -euo pipefail
cd /kaggle/working
curl -fLsS https://github.com/ggml-org/llama.cpp/archive/refs/tags/b12900.tar.gz | tar -xz
cd llama.cpp-b12900
python -m pip install -r requirements/requirements-convert_hf_to_gguf.txt
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_SERVER=OFF
cmake --build build --target llama-quantize -j2
python - <<'PY'
from huggingface_hub import snapshot_download
snapshot_download('thangvip/qwen3-1.7b-vietnamese-legal-grpo-phase-2',
                  revision='b270ee9f3c8ea72cea9ff0f82ece6b40bb8b67a8',
                  local_dir='/kaggle/working/hf-h1', token=False,
                  allow_patterns=['*.json', '*.jinja', '*.txt', 'model.safetensors'])
PY
python convert_hf_to_gguf.py /kaggle/working/hf-h1 --outfile /tmp/h1-f16.gguf --outtype f16 --use-temp-file
build/bin/llama-quantize /tmp/h1-f16.gguf /kaggle/working/model-Q4_K_M.partial.gguf Q4_K_M 2
mv /kaggle/working/model-Q4_K_M.partial.gguf /kaggle/working/model-Q4_K_M.gguf
sha256sum /kaggle/working/model-Q4_K_M.gguf
ls -lh /kaggle/working/model-Q4_K_M.gguf
```

Nguồn: [llama.cpp b12900](https://github.com/ggml-org/llama.cpp/tree/b12900),
[model card gốc](https://huggingface.co/thangvip/qwen3-1.7b-vietnamese-legal-grpo-phase-2).
