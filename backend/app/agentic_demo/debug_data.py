"""Ánh xạ trace sang nhãn eval mà không ghi câu hỏi gốc vào trace."""
import re
import unicodedata
from functools import cache
from hashlib import sha256


def question_key(question):
    text = unicodedata.normalize('NFKC', question).casefold()
    return sha256(' '.join(re.findall(r'[^\W_]+', text)).encode()).hexdigest()


@cache
def eval_labels():
    from .runtime import rows

    found, ambiguous = {}, set()
    for case in rows('eval.jsonl'):
        if not case['expected_chunk_ids']:
            continue
        key = question_key(case['question'])
        if key in found and set(found[key]['expected_chunk_ids']) != set(case['expected_chunk_ids']):
            ambiguous.add(key)
        found[key] = case
    return {key: case for key, case in found.items() if key not in ambiguous}


def case_for(trace):
    key = trace.get('question_key')
    if not key:
        return None
    try:
        return eval_labels().get(key)
    except FileNotFoundError:
        return None


def rag_debug(demo, question):
    from .tracing import Trace

    trace = Trace(demo.traces, 'rag_debug')
    status = 'error'
    try:
        state = demo._input(question, 'direct')
        output = trace.wrap('guard', demo._guard)(state)
        hits = []
        status = 'blocked' if output.get('result') else 'ok'
        if status == 'ok':
            def retrieve(current):
                raw = demo.law.model_copy(update={'k': 10}).invoke(current['query'])
                evidence = [{key: doc.metadata[key] for key in ('chunk_id', 'explain')} for doc in raw]
                return evidence, {'hits': evidence}
            hits = trace.wrap('retrieve', retrieve)({**state, **output})
        return {'hits': hits, 'trace_id': trace.id, 'status': status}
    finally:
        trace.finish(status)
