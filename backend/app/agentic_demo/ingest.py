"""Đưa văn bản đã che vào checkpoint, giữ byte tải lên ngoài graph state."""
from dataclasses import dataclass, replace
from threading import Lock

from app.audio.spoken_pii import mask_spoken

from .guard import guard
from .lang import detect_language
from .ocr import read_document
from .speech import transcribe

_MEDIA = Lock()  # Tránh chạy ASR và OCR cùng lúc trên máy demo.
MAX_CHARS = 6000


class EmptyInputError(ValueError):
    """Tệp không có văn bản dùng được."""


@dataclass(repr=False)
class Incoming:
    kind: str
    payload: str | bytes
    mime: str = ''


def guarded(text, *, spoken_redacted=False):
    decision = guard(text)
    if spoken_redacted and decision.action != 'block' and 'pii' not in decision.reasons:
        decision = replace(decision, action='mask', reasons=['pii', *decision.reasons])
    summary = {'action': decision.action, 'reasons': decision.reasons, 'keyword_count': len(decision.keywords),
               'tokens_before': decision.tokens_before, 'tokens_after': decision.tokens_after,
               'token_counts_estimated': True}
    return {'masked': decision.masked_text, 'compact': decision.compact_query, 'guard_data': summary}


def ingest_input(incoming, trace):
    kind = incoming.kind
    source = {'type': kind}
    spoken_redacted = False
    if kind == 'text':
        text = incoming.payload
    else:
        def extract(_):
            if kind == 'audio':
                raw, info = transcribe(incoming.payload, incoming.mime)
                safe = mask_spoken(raw, mapping={})
                masked = raw != safe
            else:
                safe, info = read_document(incoming.payload, incoming.mime)
                masked = False
            info = {**info, 'chars': len(safe), 'language': info.get('language') or detect_language(safe)}
            return (safe, masked, info), info

        with _MEDIA:
            text, spoken_redacted, info = trace.wrap('asr' if kind == 'audio' else 'ocr', extract)({})
        source.update(info)
    if not text.strip():
        raise EmptyInputError('Không tìm thấy nội dung văn bản hoặc lời nói.')
    source.update(chars=len(text), truncated=len(text) > MAX_CHARS)
    clean = guarded(text[:MAX_CHARS], spoken_redacted=spoken_redacted)
    return {**clean, 'source': source}, source


def detect_node(state):
    code = detect_language(state['masked'], state['source'].get('language', 'vi'))
    return {'language': code}, {'language': code}
