# Triển khai media: Kaggle Unicorn hoặc HF Space

Docker Space trên tài khoản HF cá nhân cần gói PRO. Nếu không có PRO, dùng [gateway Kaggle
Unicorn (K2)](../interview-demo/llm-routing.md#bật-lại-kaggle-trước-buổi-phỏng-vấn-3-lệnh).
Gateway phục vụ cả LLM, ASR và OCR qua cùng tunnel và `LAWVN_UNICORN_KEY` (chỉ phía server).
PhoWhisper dùng CTranslate2 CUDA `int8_float16` với model public `minhbe/phowhisper-small-ct2`;
VietOCR dùng ONNX Runtime CUDA cho nhận dạng, fallback CPU nếu provider không khởi tạo được.
Detector PP-OCRv5 vẫn chạy CPU. Kiểm `LAWVN_OCR_PROVIDER` để biết provider thực tế.

**Chọn Kaggle ở backend:** bỏ `MEDIA_SPACE_URL` (và không cần `MEDIA_API_KEY` riêng). Client
đọc cùng toạ độ với Unicorn: override `DEMO_PRIMARY_LLM_URL` hoặc file `endpoint.env` ở local;
Vercel/P1 dùng `runtime_config.unicorn_endpoint` nếu không có override/file. Cấp
`LAWVN_UNICORN_KEY` và cấu hình Neon tại Vercel/P1; chạy lệnh nhập log với `--sync-neon`
sau mỗi lần tunnel đổi. Client bỏ `/v1` để gọi `/asr` và `/ocr`. Nếu đặt `MEDIA_SPACE_URL`,
client chọn Space và chỉ dùng `MEDIA_API_KEY`, không gửi lại tệp sang Kaggle khi có lỗi.
Không gửi hồ sơ thật tới tunnel demo.

## Phương án HF Space (S1)

S1 chỉ chuẩn bị mã và đo local. **Chỉ Claude chạy các bước tạo repo/đặt secret/upload sau khi
được duyệt**. Xác nhận quyền phân phối model PhoWhisper đã chuyển đổi trước khi upload.

### 1. Chuẩn bị model và quyền

- Dùng `E:\LawVN-Lab\models\phowhisper-small-ct2` đã có. Nếu chưa có, chạy PowerShell từ thư
  mục gốc monorepo: `./scripts/demo/convert_phowhisper.ps1 -Size small`. Đầu ra là CTranslate2
  int8, không phải checkpoint Transformers; không ghi đè nếu thư mục đã tồn tại.
- Chuẩn bị một token HF có quyền ghi hai repo cho thao tác triển khai, và token **khác** có
  quyền chỉ đọc repo CT2 riêng tư để làm secret `HF_TOKEN` của Space. Dùng một khoá media ngẫu
  nhiên đủ mạnh (ít nhất 32 byte ngẫu nhiên, biểu diễn ASCII không có khoảng trắng), lưu trong
  kho secret; dùng cùng giá trị cho `MEDIA_API_KEY` trên Space và Vercel.

### 2. Claude: tạo repo và upload bằng Hugging Face Hub SDK

Từ thư mục gốc monorepo, cài SDK (`python -m pip install huggingface-hub==2.5.0`). Chạy
`python` trong terminal tương tác rồi nhập đoạn sau (hoặc lưu đoạn này thành script cục bộ để
chạy). Nhập token/khoá ở prompt ẩn, không đưa giá trị vào argv, mã nguồn hoặc log. Thay
`YOUR_NAMESPACE` bằng tài khoản/tổ chức triển khai. Script dành cho repo **mới**; nếu bị
gián đoạn, kiểm tra quyền riêng tư/cấu hình và tiếp tục từ bước còn thiếu, không đổi visibility.

```python
from getpass import getpass
from pathlib import Path
from huggingface_hub import HfApi

namespace = 'YOUR_NAMESPACE'
model_id = f'{namespace}/phowhisper-small-ct2'
space_id = f'{namespace}/lawvn-media'
ct2 = Path(r'E:\LawVN-Lab\models\phowhisper-small-ct2')
model_files = ['config.json', 'model.bin', 'tokenizer.json', 'preprocessor_config.json']
assert all((ct2 / name).is_file() for name in model_files), 'Thiếu file CT2'

api = HfApi(token=getpass('HF token triển khai: '))
api.create_repo(model_id, repo_type='model', private=True)
api.upload_folder(repo_id=model_id, repo_type='model', folder_path=ct2,
                  allow_patterns=[*model_files, 'vocabulary.*'])

# Dùng Space public để Bearer của ứng dụng không phải chia sẻ với xác thực HF ở proxy.
# Mã nguồn Space public; model CT2 vẫn private và hai POST vẫn yêu cầu MEDIA_API_KEY.
api.create_repo(space_id, repo_type='space', private=False, space_sdk='docker',
                space_hardware='cpu-basic')
api.add_space_variable(space_id, 'ASR_MODEL_REPO', model_id)
api.add_space_secret(space_id, 'HF_TOKEN', getpass('HF token chỉ đọc repo model: '))
api.add_space_secret(space_id, 'MEDIA_API_KEY', getpass('Khoá media dùng chung: '))
api.upload_folder(repo_id=space_id, repo_type='space', folder_path='deploy/hf-space-media',
                  allow_patterns=['README.md', 'Dockerfile', 'requirements.txt', 'app.py', 'ocr_engine.py'])
```

Sau khi build: lấy URL ứng dụng `https://<space-subdomain>.hf.space` (không dùng URL trang
`huggingface.co/spaces/...`). Xác nhận `/health` trả `200`, POST không khoá trả `401` và POST
với khoá trả `200` cho cả WAV mẫu lẫn ảnh mẫu; đo lần đầu và lần đã nạp model. Không gửi hồ sơ
thật trong smoke test. Đọc log build/runtime nếu lỗi, không in headers hay giá trị secret.

### 3. P1 / Vercel

- Đặt biến **chỉ phía server**, đúng môi trường Preview/Production: `MEDIA_SPACE_URL` là URL
  `https://…hf.space` ở trên, `MEDIA_API_KEY` là khoá dùng chung; redeploy. Không đặt tiền tố
  `NEXT_PUBLIC_` và không đưa `HF_TOKEN` vào Vercel.
- P1 gọi `backend/app/agentic_demo/media_remote.py`: `transcribe(data, filename)` trả
  `(text, {"duration_seconds": …})`; `read_document(data, filename)` trả `(text, {"pages": …})`.
  Tên tệp cần đúng đuôi. Dùng threadpool nếu gọi từ route async; xử lý `MediaRemoteError` theo
  `status_code` và thông báo đã lọc. Không tự động gửi lại media khi Space báo bận hoặc timeout.
- Client chờ đọc 90 giây (kết nối 10 giây). Cần kiểm tra giới hạn thời gian function đủ cho
  lượt đánh thức và chi phí tải tệp; nếu lạnh quá lâu, thử `/health` rồi yêu cầu người dùng thử
  lại. `/health` không tải model. Kiểm tra giới hạn payload của Vercel (thường 4,5 MB mỗi
  function); mức 10/15 MB là của Space, **không** đảm bảo Vercel nhận được tương ứng.
- S1 không sửa route, `backend/vercel.json` hay frontend. Chỉ dùng demo với dữ liệu có quyền
  gửi tới dịch vụ bên ngoài và thông báo cho người dùng về việc xử lý trên HF Spaces.
