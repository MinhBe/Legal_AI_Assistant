"""FastAPI adapter: upload và streaming chỉ trả bản chép, không gửi chat."""
import asyncio
import inspect
import json
from pathlib import Path
from time import monotonic, perf_counter

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

from . import engine
from ._audio import AUDIO_LIMIT, MAX_SECONDS, RATE, AudioInputError, MediaTypeError

FRAME = RATE * 2 // 50  # 20 ms, mono int16 little-endian
PARTIAL = 75  # 1.5 s
SILENCE = 40  # 0.8 s
WINDOW = 1000  # 20 s
SESSION_SECONDS = MAX_SECONDS
_STATIC = Path(__file__).with_name('static')


class _TooLarge(MultiPartException):
    pass


async def _read_file(request):
    content_type = request.headers.get('content-type', '')
    if content_type.partition(';')[0].strip().lower() != 'multipart/form-data':
        raise HTTPException(415, 'Cần tải lên bằng multipart/form-data.')

    async def bounded_stream():
        seen = 0
        async for chunk in request.stream():
            seen += len(chunk)
            if seen > AUDIO_LIMIT + 64 * 1024:
                # Parser đóng các file tạm khi nhận MultiPartException.
                raise _TooLarge('Tệp vượt 15 MiB.')
            yield chunk

    try:
        form = await MultiPartParser(request.headers, bounded_stream(), max_files=1, max_fields=0).parse()
    except _TooLarge as exc:
        raise HTTPException(413, str(exc)) from None
    except MultiPartException:
        raise HTTPException(400, 'Multipart không hợp lệ.') from None
    try:
        file = form.get('file')
        if not isinstance(file, UploadFile):
            raise HTTPException(422, 'Thiếu trường file.')
        if (file.size or 0) > AUDIO_LIMIT:
            raise HTTPException(413, 'Tệp vượt 15 MiB.')
        return await file.read(AUDIO_LIMIT + 1), file.content_type
    finally:
        await form.close()


class _Utterance:
    def __init__(self):
        self.buffer = bytearray()
        self.silent = 0
        self.new = 0

    def push(self, frame):
        import numpy as np

        samples = np.frombuffer(frame, dtype='<i2').astype('float32')
        voice = np.dot(samples, samples) >= len(samples) * (32768 * 0.008) ** 2
        if not self.buffer and not voice:
            return None
        self.buffer.extend(frame)
        self.new += 1
        self.silent = 0 if voice else self.silent + 1
        if self.silent >= SILENCE or len(self.buffer) >= WINDOW * FRAME:
            return 'final'
        if self.new >= PARTIAL:
            self.new = 0
            return 'partial'
        return None

    async def emit(self, ws, kind, notify):
        pcm = bytes(self.buffer[:len(self.buffer) - self.silent * FRAME])
        if kind == 'final':
            self.__init__()
        tic = perf_counter()
        text = await run_in_threadpool(engine.transcribe_pcm, pcm, 1 if kind == 'partial' else 2) if pcm else ''
        await ws.send_json({'type': kind, 'text': text})
        await notify(kind, text, {'language': 'vi', 'duration_s': len(pcm) / (2 * RATE),
                                  'elapsed_ms': round((perf_counter() - tic) * 1000, 3)})


async def _stream(ws, notify):
    utterance = _Utterance()
    deadline = monotonic() + SESSION_SECONDS
    remaining = SESSION_SECONDS * 50
    while remaining and deadline > monotonic():
        try:
            event = await asyncio.wait_for(ws.receive(), timeout=max(0, deadline - monotonic()))
        except asyncio.TimeoutError:
            break
        if event['type'] == 'websocket.disconnect':
            return
        pcm = event.get('bytes')
        if pcm is None:
            msg = event.get('text') or ''
            try:
                stop = len(msg) <= 64 and json.loads(msg) == {'type': 'stop'}
            except ValueError:
                stop = False
            if stop:
                break
        elif 0 < len(pcm) <= 10 * FRAME and len(pcm) % FRAME == 0:
            for offset in range(0, min(len(pcm), remaining * FRAME), FRAME):
                remaining -= 1
                kind = utterance.push(pcm[offset:offset + FRAME])
                if kind:
                    await utterance.emit(ws, kind, notify)
                if deadline <= monotonic():
                    break
            continue
        await ws.send_json({'type': 'error', 'code': 'invalid_frame'})
        await ws.close(code=1003)
        return
    await utterance.emit(ws, 'final', notify)
    await ws.close()


def create_router(*, dependencies=(), on_transcript=None, select_subprotocol=None) -> APIRouter:
    """Gắn dependency xác thực cho HTTP/WS; tài nguyên JS không chứa dữ liệu riêng."""
    router = APIRouter()
    asr = APIRouter(dependencies=list(dependencies))

    async def notify(kind, text, info):
        if on_transcript is None:
            return
        try:
            result = await run_in_threadpool(on_transcript, kind, text, info.copy())
            if inspect.isawaitable(result):
                await result
        except Exception:  # noqa: BLE001 - Trace không được làm hỏng bản chép.
            pass

    @asr.post('/asr', openapi_extra={'requestBody': {'required': True, 'content': {
        'multipart/form-data': {'schema': {'type': 'object', 'required': ['file'],
                                            'properties': {'file': {'type': 'string', 'format': 'binary'}}}},
    }}})
    async def upload(request: Request):
        data, mime = await _read_file(request)
        tic = perf_counter()
        try:
            text, info = await run_in_threadpool(engine.transcribe_file, data, mime)
        except engine.AsrBusy:
            raise HTTPException(409, 'ASR đang bận.') from None
        except MediaTypeError:
            raise HTTPException(415, 'Định dạng hoặc MIME âm thanh không hợp lệ.') from None
        except AudioInputError as exc:
            raise HTTPException(422, str(exc)) from None
        except Exception:  # noqa: BLE001 - Không trả chi tiết lỗi engine.
            raise HTTPException(503, 'Chưa thể chép lời.') from None
        info = {**info, 'elapsed_ms': round((perf_counter() - tic) * 1000, 3)}
        await notify('file', text, info)
        return {'text': text, **{key: info[key] for key in ('language', 'model', 'duration_s', 'elapsed_ms')}}

    @asr.websocket('/asr/stream')
    async def stream(ws: WebSocket):
        protocol = select_subprotocol(ws) if select_subprotocol is not None else None
        await ws.accept(subprotocol=protocol)
        if not engine.SESSION.acquire(blocking=False):
            await ws.send_json({'type': 'error', 'code': 'busy'})
            await ws.close(code=1013)
            return
        try:
            await _stream(ws, notify)
        except (WebSocketDisconnect, OSError):
            pass
        except Exception:  # noqa: BLE001 - Không trả chi tiết lỗi engine.
            await ws.send_json({'type': 'error', 'code': 'unavailable'})
            await ws.close(code=1011)
        finally:
            engine.SESSION.release()

    @router.get('/lawvn-voice.js', include_in_schema=False)
    def client_js():
        return FileResponse(_STATIC / 'lawvn-voice.js', media_type='text/javascript')

    @router.get('/lawvn-voice-worklet.js', include_in_schema=False)
    def worklet_js():
        return FileResponse(_STATIC / 'lawvn-voice-worklet.js', media_type='text/javascript')

    router.include_router(asr)
    return router
