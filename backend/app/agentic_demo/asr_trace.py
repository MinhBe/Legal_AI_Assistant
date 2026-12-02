"""Ứng dụng chủ chỉ ghi bản chép đã che PII; client vẫn nhận nguyên văn."""
from contextvars import ContextVar

from app.audio.spoken_pii import mask_spoken

from .guard import guard
from .obs import demo_client
from .runtime import traces
from .tracing import Trace

role_for_trace = ContextVar('demo_asr_role', default=None)


def record_transcript(kind, text, info, *, variant='voice', store=None):
    if not text.strip() or kind == 'partial':
        return
    summary = {**info, 'chars': len(text), 'utterance_kind': kind,
               'transcript_masked': guard(mask_spoken(text, mapping={})).masked_text[:500]}
    trace = Trace(store if store is not None else traces(), 'asr')
    trace.row['variant'] = variant
    trace.wrap('asr', lambda _: (None, summary))({})
    trace.finish('ok')
    client = demo_client()
    if client is not None:
        client.trace(id=trace.id, name='asr', user_id=role_for_trace.get(), tags=[f'variant={variant}'],
                     metadata={**summary, 'status': 'ok'})
