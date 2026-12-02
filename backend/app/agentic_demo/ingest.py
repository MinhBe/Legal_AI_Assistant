"""Đưa văn bản đã che vào checkpoint, giữ byte tải lên ngoài graph state."""
from dataclasses import dataclass, replace
from threading import Lock

from app.audio.spoken_pii import mask_spoken

from .debug_data import question_key
from .guard import guard, sanitize
from .lang import detect_language
from .ocr import read_document
from .speech import transcribe

_MEDIA = Lock()  # Tránh chạy ASR và OCR cùng lúc trên máy demo.
MAX_CHARS = 6000
_EMPTY = 'Không tìm thấy nội dung văn bản hoặc lời nói.'


class EmptyInputError(ValueError):
    """Tệp không có văn bản dùng được."""


@dataclass(repr=False)
class Incoming:
    kind: str
    payload: str | bytes
    mime: str = ''
    origin: str = 'text'
    note: str = ''


def guarded(text, *, spoken_redacted=False):
    decision = guard(text)
    if spoken_redacted and decision.action != 'block' and 'pii' not in decision.reasons:
        decision = replace(decision, action='mask', reasons=['pii', *decision.reasons])
    summary = {'action': decision.action, 'reasons': decision.reasons, 'keyword_count': len(decision.keywords),
               'tokens_before': decision.tokens_before, 'tokens_after': decision.tokens_after,
               'guard_terms_lost': decision.guard_terms_lost, 'token_counts_estimated': True}
    return {'masked': decision.masked_text, 'compact': decision.compact_query, 'guard_data': summary,
            'question_key': question_key(sanitize(text))}


def _prepare(text, source, *, spoken_redacted=False):
    if not text.strip():
        raise EmptyInputError(_EMPTY)
    source.update(chars=len(text), truncated=len(text) > MAX_CHARS)
    clean = guarded(text[:MAX_CHARS], spoken_redacted=spoken_redacted)
    return {**clean, 'source': source}, source


def ingest_input(incoming, trace):
    kind = incoming.kind
    source = {'type': kind}
    if kind == 'text':
        if incoming.origin == 'audio':
            text = mask_spoken(incoming.payload, mapping={})
            return _prepare(text, {'type': 'audio'}, spoken_redacted=text != incoming.payload)
        return _prepare(incoming.payload, source)

    def extract(_):
        if kind == 'audio':
            raw, info = transcribe(incoming.payload, incoming.mime)
            text = mask_spoken(raw, mapping={})
            spoken_redacted = raw != text
        else:
            text, info = read_document(incoming.payload, incoming.mime)
        info = {**info, 'chars': len(text), 'language': info.get('language') or detect_language(text)}
        if kind == 'audio':
            if not text.strip():
                return None, {**info, 'transcript_masked': ''}
            media_source = {**source, **{k: v for k, v in info.items() if k != 'asr_quality'}}
            prepared = _prepare(text, media_source, spoken_redacted=spoken_redacted)
            return prepared, {**info, 'transcript_masked': prepared[0]['masked'][:500]}
        return (text, info), info

    with _MEDIA:
        extracted = trace.wrap('asr' if kind == 'audio' else 'ocr', extract)({})
    if kind == 'audio':
        if extracted is None:
            raise EmptyInputError(_EMPTY)
        return extracted
    text, info = extracted
    if not text.strip():
        raise EmptyInputError(_EMPTY)
    return _prepare(f'{incoming.note}\n{text}' if incoming.note else text, {**source, **info})


def detect_node(state):
    code = detect_language(state['masked'], state['source'].get('language', 'vi'))
    return {'language': code}, {'language': code}
