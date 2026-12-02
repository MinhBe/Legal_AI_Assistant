# LawVN Voice

Chép lời nguyên văn bằng PhoWhisper tiếng Việt: đọc qua mic hoặc thả tệp âm thanh vào ô nhập. Không viết lại, không tự gửi chat, không cần CDN.

## Cài và gắn

```sh
pip install -e packages/lawvn-voice
```

```python
from fastapi import Depends, FastAPI
from lawvn_voice import create_router
from my_auth import current_user  # dependency thực sự từ chối khách chưa xác thực
app = FastAPI()
app.include_router(create_router(dependencies=[Depends(current_user)]), prefix="/api/voice")
```

```html
<script src="/api/voice/lawvn-voice.js"></script>
<script>const voice = attachVoice(document.querySelector('#question'), {baseUrl:'/api/voice'});</script>
```

Đặt script sau `<textarea id="question">`. `voice.busy` cho app biết đang chép; gọi `voice.destroy()` khi bỏ ô nhập. Final chèn tại con trỏ hoặc thay vùng chọn, phát sự kiện `input`; partial hiển thị mờ sát ô nhập, không nằm trong giá trị nháp. Mic cần HTTPS hoặc localhost. Hai file JS công khai, dependency bảo vệ POST/WS. Dùng cùng origin và dependency nhận `HTTPConnection` nếu xác thực cả hai; WebSocket trình duyệt không gửi được header Bearer tùy ý, dùng cookie phiên cùng origin có kiểm tra Origin hoặc proxy do app chủ quản lý. CSP cần cho phép `script-src` và `connect-src` tới nguồn phù hợp.

## Model và API

- `LAWVN_VOICE_MODEL`: đường dẫn model CTranslate2 offline, mặc định `E:\LawVN-Lab\models\phowhisper-small-ct2`. CPU int8, `vi` cố định; không tải model, nạp lúc cần, bỏ cache sau 10 phút rảnh. Dự trù khoảng **450 MB** cho model theo yêu cầu thiết kế; chưa đo RSS trong V6, cần thêm RAM cho giải mã và app.
- `POST /asr`: multipart trường `file`, tối đa 15 MiB / 120 s sau giải mã bằng PyAV. WAV, WebM, OGG, FLAC, M4A, MP3; không nhận video. JSON có `text`, `language`, `model`, `duration_s`, `elapsed_ms`. `409` nếu bận, `413` nếu vượt kích thước, `415` nếu sai loại, `422` nếu không giải mã được/quá thời lượng. UI dùng POST cả khi thả tệp và khi WS không dùng được.
- `WS /asr/stream`: binary PCM mono int16 **little-endian**, 16 kHz; mỗi message 640–6400 byte, bội 640. Server trả `{"type":"partial","text":"…"}` khoảng mỗi 1,5 s âm thanh, `final` khi ngắt lời hoặc câu đủ 20 s. `{"type":"stop"}` hoặc giới hạn 120 s tường/âm thanh chốt final (có thể rỗng) rồi đóng 1000; lượt decode có thể xong sau mốc. Một phiên ASR mỗi tiến trình, dùng chung với POST; WS bận trả `{"type":"error","code":"busy"}` và đóng 1013. Proxy/server nên đặt giới hạn frame và hàng đợi (Uvicorn: `--ws-max-size 6400 --ws-max-queue 16`).
- Hook tùy chọn `on_transcript(kind, text, info)` nhận `file`, `partial` hoặc `final`, sync hoặc async. Hook là quan sát, không biến đổi bản chép; app chủ quyết định lọc PII trước khi lưu. Package không ghi trace hay gọi Langfuse.

Kiểm tra không tải model: `python -m pytest -q packages/lawvn-voice/tests` và `node packages/lawvn-voice/tests/ui.cjs`.
