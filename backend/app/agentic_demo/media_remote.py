"""Client đồng bộ ASR/OCR cho Kaggle hoặc HF Space; không nạp model trên Vercel."""
import os

import httpx

TIMEOUT = httpx.Timeout(90.0, connect=10.0)


class MediaRemoteError(RuntimeError):
    """Thông báo đã lọc, với mã HTTP gợi ý cho tầng API."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


def _runtime_url() -> str | None:
    if not os.getenv('NEON_DATABASE_URL'):
        return None
    try:
        from app.v55_cloud_llm import unicorn_endpoint

        return unicorn_endpoint()
    except Exception:  # noqa: BLE001 — không lộ lỗi/DSN của runtime_config
        raise MediaRemoteError(503, 'Không đọc được endpoint Kaggle từ runtime_config.') from None


def _config() -> tuple[httpx.URL, str]:
    url = os.getenv('MEDIA_SPACE_URL', '').strip()
    if url:
        name, key = 'MEDIA_API_KEY', os.getenv('MEDIA_API_KEY')
    else:
        from .llm_routing import primary_coordinates

        coordinates = primary_coordinates()
        url = coordinates[0] if coordinates else _runtime_url()
        name = os.getenv('DEMO_PRIMARY_LLM_KEY_ENV') or 'LAWVN_UNICORN_KEY'
        key = os.getenv(name, '').strip()
        url = (url or '').removesuffix('/v1')
    error = MediaRemoteError(503, 'MEDIA_SPACE_URL hoặc endpoint Kaggle thiếu/không hợp lệ.')
    try:
        base = httpx.URL(url)
    except httpx.InvalidURL:
        raise error from None
    local = base.host in {'localhost', '127.0.0.1', '::1'} and base.scheme == 'http'
    if not base.host or not (base.scheme == 'https' or local) or base.userinfo or base.query or base.fragment:
        raise error
    if not key or not key.isascii() or not all(33 <= ord(char) <= 126 for char in key):
        raise MediaRemoteError(503, f'Thiếu khoá cho dịch vụ media ({name}).')
    return base, key


def _status_error(status: int) -> MediaRemoteError:
    if status in (401, 403):
        return MediaRemoteError(502, 'Dịch vụ media từ chối khoá; kiểm tra cấu hình.')
    if status == 429:
        return MediaRemoteError(429, 'Dịch vụ media đang bận, vui lòng thử lại sau.')
    if status == 413:
        return MediaRemoteError(413, 'Tệp vượt giới hạn dung lượng, thời lượng hoặc số trang.')
    if status in (400, 408, 415, 422):
        return MediaRemoteError(status, 'Tệp tải lên không hợp lệ hoặc không đọc được.')
    if status in (502, 503, 504):
        return MediaRemoteError(503, 'Dịch vụ media có thể đang ngủ, đang khởi động hoặc đã dừng.')
    if 300 <= status < 400:
        return MediaRemoteError(502, 'Dịch vụ media trả về chuyển hướng; kiểm tra endpoint.')
    return MediaRemoteError(502, f'Dịch vụ media trả lỗi HTTP {status}.')


def _request(route: str, data: bytes, filename: str) -> dict:
    base, key = _config()
    url = base.copy_with(path=base.path.rstrip('/') + route)
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False, trust_env=False) as client:
        try:
            response = client.post(url, headers={'Authorization': f'Bearer {key}'},
                                   files={'file': (filename, data, 'application/octet-stream')})
        except httpx.ReadTimeout:
            raise MediaRemoteError(504, 'Dịch vụ media chưa phản hồi sau 90 giây.') from None
        except httpx.TimeoutException:
            raise MediaRemoteError(504, 'Kết nối hoặc tải tệp lên dịch vụ media quá thời gian.') from None
        except (httpx.HTTPError, httpx.InvalidURL):
            raise MediaRemoteError(503, 'Không liên lạc được với dịch vụ media.') from None
    if not response.is_success:
        raise _status_error(response.status_code)
    try:
        payload = response.json()
    except ValueError:
        raise MediaRemoteError(502, 'Phản hồi dịch vụ media không hợp lệ.') from None
    if not isinstance(payload, dict) or not isinstance(payload.get('text'), str):
        raise MediaRemoteError(502, 'Phản hồi dịch vụ media không hợp lệ.')
    return payload


def transcribe(data: bytes, filename: str) -> tuple[str, dict]:
    """Gửi tệp âm thanh qua /asr; filename phải có đuôi định dạng thật."""
    payload = _request('/asr', data, filename)
    duration = payload.get('duration_seconds')
    if type(duration) not in (int, float) or not 0 < duration <= 120:
        raise MediaRemoteError(502, 'Thời lượng trong phản hồi media không hợp lệ.')
    return payload['text'], {'duration_seconds': duration}


def read_document(data: bytes, filename: str) -> tuple[str, dict]:
    """Gửi ảnh/PDF qua /ocr; filename phải có đuôi định dạng thật."""
    payload = _request('/ocr', data, filename)
    pages = payload.get('pages')
    if type(pages) is not int or not 1 <= pages <= 10:
        raise MediaRemoteError(502, 'Số trang trong phản hồi media không hợp lệ.')
    return payload['text'], {'pages': pages}
