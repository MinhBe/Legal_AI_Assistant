"""API media độc lập; chạy một Uvicorn worker để giữ đúng giới hạn CPU."""
import asyncio
import hmac
import logging
import os
import subprocess
from contextlib import asynccontextmanager
from functools import cache
from pathlib import Path

import ocr_engine
from fastapi import FastAPI, HTTPException, Request
from ocr_engine import BadMedia
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile

ASR_LIMIT = 15_000_000
OCR_LIMIT = 10_000_000
MULTIPART_OVERHEAD = 65_536
QUEUE_SECONDS = 3
UPLOAD_SECONDS = 20
SAMPLE_RATE = 16000
MAX_AUDIO_SECONDS = 120
AUDIO = {'.webm': 'matroska', '.ogg': 'ogg', '.wav': 'wav', '.mp3': 'mp3'}
LOG = logging.getLogger('uvicorn.error')


@asynccontextmanager
async def lifespan(app):
    app.state.admitted = asyncio.Semaphore(2)  # một slot chạy, một slot chờ
    app.state.worker = asyncio.Lock()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@cache
def _asr_engine():
    from faster_whisper import WhisperModel

    model = os.getenv('ASR_MODEL_DIR') or os.getenv('ASR_MODEL_REPO')
    if not model:
        raise RuntimeError('Thiếu ASR_MODEL_REPO.')
    if os.getenv('ASR_MODEL_DIR') and not Path(model).is_dir():
        raise RuntimeError('Không tìm thấy thư mục model ASR.')
    device = os.getenv('ASR_DEVICE', 'cpu')
    return WhisperModel(model, device=device, compute_type='int8_float16' if device == 'cuda' else 'int8',
                        cpu_threads=2, num_workers=1, use_auth_token=os.getenv('HF_TOKEN') or False)


def transcribe(data, suffix):
    import numpy as np

    try:
        decoded = subprocess.run(
            [os.getenv('FFMPEG_BINARY', 'ffmpeg'), '-nostdin', '-v', 'error', '-xerror',
             '-protocol_whitelist', 'pipe', '-threads', '2', '-f', AUDIO[suffix], '-i', 'pipe:0',
             '-map', '0:a:0', '-vn', '-ac', '1', '-ar', str(SAMPLE_RATE),
             '-t', str(MAX_AUDIO_SECONDS + 1), '-f', 's16le', 'pipe:1'],
            check=False, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=20,
        )
    except subprocess.TimeoutExpired:
        raise BadMedia(422, 'Giải mã âm thanh quá lâu.') from None
    if decoded.returncode or not decoded.stdout:
        raise BadMedia(422, 'Không đọc được âm thanh.')
    samples = np.frombuffer(decoded.stdout, dtype='<i2')
    duration = len(samples) / SAMPLE_RATE
    if duration > MAX_AUDIO_SECONDS:
        raise BadMedia(413, 'Âm thanh vượt quá 120 giây.')
    segments, _ = _asr_engine().transcribe(samples.astype(np.float32) / 32768, language='vi')
    return ' '.join(part.text.strip() for part in segments).strip(), duration


def authorize(request):
    key = os.getenv('MEDIA_API_KEY')
    if not key:
        raise HTTPException(503, 'Dịch vụ media chưa cấu hình.')
    scheme, _, candidate = request.headers.get('authorization', '').partition(' ')
    if scheme.lower() != 'bearer' or not hmac.compare_digest(candidate.encode(), key.encode()):
        raise HTTPException(401, 'Khoá media không hợp lệ.', headers={'WWW-Authenticate': 'Bearer'})


async def _read_upload(request, limit, formats):
    content_type = request.headers.get('content-type', '').split(';', 1)[0].strip().lower()
    if content_type != 'multipart/form-data':
        raise HTTPException(415, 'Cần gửi multipart/form-data.')
    max_body = limit + MULTIPART_OVERHEAD
    length = request.headers.get('content-length')
    if length is not None:
        if not length.isascii() or not length.isdecimal() or len(length) > 12:
            raise HTTPException(400, 'Content-Length không hợp lệ.')
        if int(length) > max_body:
            raise HTTPException(413, 'Tệp vượt giới hạn dung lượng.')
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > max_body:
            raise HTTPException(413, 'Tệp vượt giới hạn dung lượng.')
        body.extend(chunk)

    async def receive():
        return {'type': 'http.request', 'body': bytes(body), 'more_body': False}

    # Chỉ parse sau khi đã giới hạn tổng số byte (kể cả chunked và multipart overhead).
    bounded = Request(request.scope, receive)
    async with bounded.form(max_files=1, max_fields=0) as form:
        upload = form.get('file')
        if not isinstance(upload, UploadFile):
            raise HTTPException(400, 'Thiếu trường tệp file.')
        suffix = Path(upload.filename or '').suffix.lower()
        if suffix not in formats:
            raise HTTPException(415, 'Định dạng tệp không được hỗ trợ.')
        data = await upload.read(limit + 1)
        if len(data) > limit:
            raise HTTPException(413, 'Tệp vượt giới hạn dung lượng.')
        if not data:
            raise HTTPException(422, 'Tệp rỗng.')
    return data, suffix


def _busy():
    return HTTPException(429, 'Dịch vụ media đang bận, vui lòng thử lại.', headers={'Retry-After': '3'})


async def _process(request, limit, formats, work):
    authorize(request)
    admitted, worker = request.app.state.admitted, request.app.state.worker
    if admitted.locked():
        raise _busy()
    async with admitted:
        try:
            async with asyncio.timeout(QUEUE_SECONDS):
                await worker.acquire()
        except TimeoutError:
            raise _busy() from None
        try:
            try:
                async with asyncio.timeout(UPLOAD_SECONDS):
                    args = await _read_upload(request, limit, formats)
            except TimeoutError:
                raise HTTPException(408, 'Tải tệp lên quá lâu.') from None
            try:
                return await run_in_threadpool(work, *args)
            except BadMedia as exc:
                raise HTTPException(exc.status, str(exc)) from None
            except Exception as exc:  # noqa: BLE001 — không đưa lỗi SDK ra API/log
                LOG.error('Xử lý media thất bại (%s)', type(exc).__name__)
                raise HTTPException(503, 'Không khởi động hoặc xử lý được media.') from None
        finally:
            worker.release()


@app.get('/health')
async def health():
    return {'status': 'ok'}


@app.post('/asr')
async def asr(request: Request):
    text, seconds = await _process(request, ASR_LIMIT, AUDIO, transcribe)
    return {'text': text, 'duration_seconds': seconds}


@app.post('/ocr')
async def ocr(request: Request):
    text, pages = await _process(request, OCR_LIMIT, ocr_engine.FORMATS, ocr_engine.read_document)
    return {'text': text, 'pages': pages}
