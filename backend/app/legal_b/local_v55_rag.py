"""V5.5 binding for the V7 corpus and the public-law model chain."""
import os
from functools import cache
from hashlib import sha256
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit
from uuid import uuid4

from app.agentic_demo import llm, runtime
from app.agentic_demo.ingest import Incoming
from app.legal_b import local_audit
from app.legal_b.local_dahl import BASE, DEFAULT, UNICORN

TRACE_DIR = Path(__file__).resolve().parents[3] / 'data/demo/v55-traces'
_LOCK = Lock()


def model():
    config = llm._provider_settings()
    route = config.cloud_route()
    fallback = None
    if route and urlsplit(route.base_url).hostname == urlsplit(BASE).hostname:
        fallback = llm.dahl_chat_model(config, route, model=DEFAULT, non_streaming=True, retry=False)
    return llm.KaggleFirstChat(llm._unicorn_model, fallback)


@cache
def _graphs():
    if os.getenv('VECTOR_BACKEND', 'qdrant') == 'qdrant' and not os.getenv('QDRANT_URL'):
        raise ValueError('V5.5 cần QDRANT_URL của kho V7 khi dùng Qdrant.')
    return runtime.build_graphs(model(), variant='v55', temporal_mode='current', local_files=True,
                                trace_dir=TRACE_DIR)


def graphs():
    with _LOCK:
        return _graphs()


def _usage(graph, result):
    trace_id = result['trace_id']
    write_usage(graph.traces.get(trace_id), 'LEGAL_RESEARCH')
    return result


def write_usage(trace, stage):
    trace_id = trace['trace_id']
    for span in trace['spans']:
        meta = span['output']
        route = meta.get('llm_route')
        actual = meta.get('model_name')
        if not route or not actual:
            continue
        call_id = f"{trace_id}:{span['node']}"
        display_model = UNICORN if route == 'kaggle_unicorn' else actual
        usage = meta.get('usage', {})
        receipt = {'id': call_id, 'variant': 'v55', 'model': display_model, 'wire_model': actual,
                   'llm_route': route, 'provider': 'Dahl' if route == 'dahl' else 'Kaggle',
                   'prompt_tokens': usage.get('input_tokens'), 'output_tokens': usage.get('output_tokens'),
                   'reasoning_tokens': usage.get('reasoning_tokens'), 'elapsed_ms': span['elapsed_ms'],
                   'usage_report': {'cached_tokens': usage.get('cache_read_tokens'),
                                    'cache_write_tokens': usage.get('cache_write_tokens')}}
        local_audit.write('model', 'MODEL_CALL_RETURNED', {'call_id': call_id, 'receipt': receipt,
                          'context': {'stage': stage}}, subject_type='model_call', subject_id=call_id)


def ask(question, thread, *, origin='text'):
    graph = graphs()
    account = thread.rsplit('-', 1)[0]
    role = account.split('-', 1)[0]
    scoped = sha256(f'lawvn-v55\0{thread}'.encode()).hexdigest()[:32]
    return _usage(graph, graph.chat(Incoming('text', question, origin=origin), f'v55:{account}', scoped, role))


def ask_file(data, mime, account, question=''):
    graph = graphs()
    scope, ident = f'v55:{account}:file', uuid4().hex
    try:
        return graph.chat(Incoming('file', data, mime, note=question), scope, ident, account.split('-', 1)[0])
    finally:
        graph.chat_graph.checkpointer.delete_thread(graph.thread_config(scope, ident)['configurable']['thread_id'])
