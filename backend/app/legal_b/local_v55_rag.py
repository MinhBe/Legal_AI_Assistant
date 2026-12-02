"""V5.5 binding for the V7 corpus and the public-law model chain."""
import os
from functools import cache
from hashlib import sha256
from pathlib import Path
from threading import Lock
from uuid import uuid4

from app.agentic_demo import llm, runtime
from app.agentic_demo.ingest import Incoming
from app.agentic_demo.tracing import record_llm_route
from app.legal_b import local_audit
from app.legal_b.local_model_catalog import (
    DAHL_MODELS,
    UNICORN_PROFILE,
    ModelId,
    dahl_route,
)
from langchain_core.runnables import RunnableLambda

TRACE_DIR = Path(__file__).resolve().parents[3] / 'data/demo/v55-traces'
_LOCK = Lock()


@cache
def _dahl_model(model_id):
    config, route = dahl_route()
    if route is None:
        raise RuntimeError('V5.5 chưa có cấu hình gateway DAHL.')
    return llm.dahl_chat_model(config, route, model=DAHL_MODELS[model_id], non_streaming=True, retry=False)


def _dahl_runnable(model_id, *, record=True):
    def invoke(messages, config):
        response = _dahl_model(model_id).invoke(messages, config=config)
        meta = response.response_metadata
        meta.setdefault('model_name', DAHL_MODELS[model_id])
        meta['llm_route'] = 'dahl'
        if record:
            record_llm_route(meta)
        return response

    # Lazy: thiếu cấu hình DAHL không chặn Unicorn khi online.
    return RunnableLambda(invoke)


@cache
def model(model_id):
    if model_id == ModelId.UNICORN:
        return llm.KaggleFirstChat(llm._unicorn_model, _dahl_runnable(ModelId.GLM, record=False))
    return _dahl_runnable(model_id)


@cache
def _graphs():
    if os.getenv('VECTOR_BACKEND', 'qdrant') == 'qdrant' and not os.getenv('QDRANT_URL'):
        raise ValueError('V5.5 cần QDRANT_URL của kho V7 khi dùng Qdrant.')
    # Một graph/retriever/checkpointer cho mọi model: đổi lựa chọn vẫn giữ ngữ cảnh phiên.
    return runtime.build_graphs(model(ModelId.UNICORN), variant='v55', temporal_mode='current',
                                local_files=True, chat_model_for=model, trace_dir=TRACE_DIR)


def graphs():
    with _LOCK:
        return _graphs()


def _result(graph, result, requested):
    trace = graph.traces.get(result['trace_id'])
    write_usage(trace, 'LEGAL_RESEARCH')
    # Ưu tiên model tạo câu trả lời; nếu không sinh câu trả lời thì xem lượt dịch truy vấn.
    meta = next((span['output'] for span in reversed(trace['spans']) if span['output'].get('llm_route')), {})
    route = meta.get('llm_route')
    used = None
    if route == 'kaggle_unicorn':
        used = ModelId.UNICORN
    elif route == 'dahl':
        used = requested if requested in DAHL_MODELS else ModelId.GLM
    info = {'requested': requested, 'used': used, 'route': route, 'fallback_reason': None}
    if reason := _fallback_reason(meta):
        info.update(fallback_reason=reason, fallback_from=ModelId.UNICORN)
    return {**result, 'model': info}


def _fallback_reason(meta):
    reason = meta.get('llm_route_reason', '')
    return reason if meta.get('llm_route') == 'dahl' and reason.startswith('kaggle_unicorn:') else None


def write_usage(trace, stage):
    trace_id = trace['trace_id']
    for span in trace['spans']:
        meta = span['output']
        route = meta.get('llm_route')
        actual = meta.get('model_name')
        if not route or not actual:
            continue
        call_id = f"{trace_id}:{span['node']}"
        display_model = UNICORN_PROFILE if route == 'kaggle_unicorn' else actual
        usage = meta.get('usage', {})
        receipt = {'id': call_id, 'variant': 'v55', 'model': display_model, 'wire_model': actual,
                   'llm_route': route, 'provider': 'Dahl' if route == 'dahl' else 'Kaggle',
                   'prompt_tokens': usage.get('input_tokens'), 'output_tokens': usage.get('output_tokens'),
                   'reasoning_tokens': usage.get('reasoning_tokens'), 'elapsed_ms': span['elapsed_ms'],
                   'usage_report': {'cached_tokens': usage.get('cache_read_tokens'),
                                    'cache_write_tokens': usage.get('cache_write_tokens')}}
        if reason := _fallback_reason(meta):
            receipt.update(fallback_from=ModelId.UNICORN, fallback_reason=reason)
        local_audit.write('model', 'MODEL_CALL_RETURNED', {'call_id': call_id, 'receipt': receipt,
                          'context': {'stage': stage}}, subject_type='model_call', subject_id=call_id)


def ask(question, thread, *, origin='text', model_id=None):
    graph = graphs()
    account = thread.rsplit('-', 1)[0]
    role = account.split('-', 1)[0]
    scoped = sha256(f'lawvn-v55\0{thread}'.encode()).hexdigest()[:32]
    # Luôn truyền lựa chọn để không trả câu trả lời cache từ model/tuyến khác.
    result = graph.chat(Incoming('text', question, origin=origin), f'v55:{account}', scoped, role,
                        model=model_id or ModelId.UNICORN)
    return _result(graph, result, model_id)


def ask_file(data, mime, account, question='', *, model_id=None):
    graph = graphs()
    scope, ident = f'v55:{account}:file', uuid4().hex
    try:
        result = graph.chat(Incoming('file', data, mime, note=question), scope, ident, account.split('-', 1)[0],
                            model=model_id or ModelId.UNICORN)
        return _result(graph, result, model_id)
    finally:
        graph.chat_graph.checkpointer.delete_thread(graph.thread_config(scope, ident)['configurable']['thread_id'])
