"""Dictation tách khỏi chat: chỉ chép lời nguyên văn; trace chỉ lưu bản đã che."""
import asyncio
import json
from time import monotonic, perf_counter

from fastapi import WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from app.audio.spoken_pii import mask_spoken

from .guard import guard
from .obs import demo_client
from .runtime import traces
from .speech import transcribe_pcm as decode_pcm
from .tracing import Trace

RATE = 16000
FRAME = RATE * 2 // 50  # 20 ms, mono int16 little-endian
PARTIAL = 75  # 1.5 s
SILENCE = 40  # 0.8 s
WINDOW = 1000  # 20 s
SESSION_SECONDS = 120


def masked(text):
    return guard(mask_spoken(text, mapping={})).masked_text if text.strip() else ''


def upload(data, mime, lang, role):
    from .speech import transcribe

    start = perf_counter()
    trace = Trace(traces(), 'asr')
    summary = {}
    status = 'error'

    def extract(_):
        raw, info = transcribe(data, mime, lang)
        # Công cụ transcript chỉ chép lời: trả nguyên văn cho ô nhập của chính người nói;
        # bản che PII chỉ dùng để ghi trace, chat vẫn qua guard khi gửi.
        summary.update(info, chars=len(raw), transcript_masked=masked(raw)[:500])
        return {'text': raw, **{k: info[k] for k in ('language', 'model', 'duration_s')},
                'elapsed_ms': round((perf_counter() - start) * 1000, 3)}, summary

    try:
        result = trace.wrap('asr', extract)({})
        status = 'ok'
        return result
    finally:
        trace.finish(status)
        try:
            client = demo_client()
            if client is not None:
                client.trace(id=trace.id, name='asr', user_id=role, tags=['variant=voice'],
                             metadata={**trace.row['spans'][0]['output'], 'status': status,
                                       'elapsed_ms': trace.row['spans'][0]['elapsed_ms']})
        except Exception:  # noqa: BLE001 - no raw ASR or engine errors in observability.
            pass


class Utterance:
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

    async def emit(self, ws, kind, lang):
        pcm = bytes(self.buffer[:len(self.buffer) - self.silent * FRAME])
        if kind == 'final':
            self.__init__()
        text = await run_in_threadpool(decode_pcm, pcm, lang, beam_size=1 if kind == 'partial' else 2) if pcm else ''
        await ws.send_json({'type': kind, 'text': text})


async def stream(ws, lang):
    utterance = Utterance()
    deadline = monotonic() + SESSION_SECONDS
    remaining = SESSION_SECONDS * 50
    try:
        while remaining and deadline > monotonic():
            try:
                event = await asyncio.wait_for(ws.receive(), timeout=max(0, deadline - monotonic()))
            except TimeoutError:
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
                        await utterance.emit(ws, kind, lang)
                    if deadline <= monotonic():
                        break
                continue
            await ws.send_json({'type': 'error', 'code': 'invalid_frame'})
            await ws.close(code=1003)
            return
        await utterance.emit(ws, 'final', lang)
        await ws.close()
    except WebSocketDisconnect:
        return
    except Exception:  # noqa: BLE001 - không trả text thô hoặc lỗi engine.
        await ws.send_json({'type': 'error', 'code': 'unavailable'})
        await ws.close(code=1011)
