"""Client đồng bộ cho Space ASR/OCR; không nạp thư viện nhận diện trên Vercel."""
import os

import httpx

TIMEOUT = httpx.Timeout(90.0, connect=10.0)


class MediaRemoteError(RuntimeError):
    """Thông báo đã lọc, với mã HTTP gợi ý cho tầng API."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


def _config() -> tuple[httpx.URL, str]:
    error = MediaRemoteError(503, 'MEDIA_SPACE_URL thiếu hoặc không hợp lệ.')
    try:
        base = httpx.URL(os.getenv('MEDIA_SPACE_URL', '').strip())
    except httpx.InvalidURL:
        raise error from None
    local = base.host in {'localhost', '127.0.0.1', '::1'} and base.scheme == 'http'
    if not base.host or not (base.scheme == 'https' or local) or base.userinfo or base.query or base.fragment:
        raise error
    key = os.getenv('MEDIA_API_KEY')
    if not key or not key.isascii() or not all(33 <= ord(char) <= 126 for char in key):
        raise MediaRemoteError(503, 'MEDIA_API_KEY thiếu hoặc không hợp lệ.')
    return base, key


def _status_error(status: int) -> MediaRemoteError:
    if status in (401, 403):
        return MediaRemoteError(502, 'Space từ chối khoá media; kiểm tra cấu hình dịch vụ.')
    if status == 429:
        return MediaRemoteError(429, 'Space media đang bận, vui lòng thử lại sau.')
    if status == 413:
        return MediaRemoteError(413, 'Tệp vượt giới hạn dung lượng, thời lượng hoặc số trang.')
    if status in (400, 408, 415, 422):
        return MediaRemoteError(status, 'Tệp tải lên không hợp lệ hoặc không đọc được.')
    if status in (502, 503, 504):
        return MediaRemoteError(503, 'Space có thể đang ngủ, khởi động hoặc bị lỗi; vui lòng thử lại sau.')
    if 300 <= status < 400:
        return MediaRemoteError(502, 'Space trả về chuyển hướng; kiểm tra MEDIA_SPACE_URL.')
    return MediaRemoteError(502, f'Space media trả lỗi HTTP {status}.')


def _request(route: str, data: bytes, filename: str) -> dict:
    base, key = _config()
    url = base.copy_with(path=base.path.rstrip('/') + route)
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False, trust_env=False) as client:
        try:
            response = client.post(url, headers={'Authorization': f'Bearer {key}'},
                                   files={'file': (filename, data, 'application/octet-stream')})
        except httpx.ReadTimeout:
            raise MediaRemoteError(504, 'Space chưa phản hồi sau 90 giây; có thể đang khởi động.') from None
        except httpx.TimeoutException:
            raise MediaRemoteError(504, 'Kết nối hoặc tải tệp lên Space media quá thời gian.') from None
        except (httpx.HTTPError, httpx.InvalidURL):
            raise MediaRemoteError(503, 'Không liên lạc được với Space media.') from None
    if not response.is_success:
        raise _status_error(response.status_code)
    try:
        payload = response.json()
    except ValueError:
        raise MediaRemoteError(502, 'Phản hồi Space media không hợp lệ.') from None
    if not isinstance(payload, dict) or not isinstance(payload.get('text'), str):
        raise MediaRemoteError(502, 'Phản hồi Space media không hợp lệ.')
    return payload


def transcribe(data: bytes, filename: str) -> tuple[str, dict]:
    """Gửi tệp âm thanh qua /asr; filename phải có đuôi định dạng thật."""
    payload = _request('/asr', data, filename)
    duration = payload.get('duration_seconds')
    if type(duration) not in (int, float) or not 0 < duration <= 120:
        raise MediaRemoteError(502, 'Thời lượng trong phản hồi Space không hợp lệ.')
    return payload['text'], {'duration_seconds': duration}


def read_document(data: bytes, filename: str) -> tuple[str, dict]:
    """Gửi ảnh/PDF qua /ocr; filename phải có đuôi định dạng thật."""
    payload = _request('/ocr', data, filename)
    pages = payload.get('pages')
    if type(pages) is not int or not 1 <= pages <= 10:
        raise MediaRemoteError(502, 'Số trang trong phản hồi Space không hợp lệ.')
    return payload['text'], {'pages': pages}
