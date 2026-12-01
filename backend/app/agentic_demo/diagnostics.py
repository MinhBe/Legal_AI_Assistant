"""Đọc bằng chứng trace; không nhầm tín hiệu kỹ thuật với lỗi đã xác nhận."""
from typing import Literal

Label = Literal['data_stale', 'retrieval_miss', 'wrong_citation', 'hallucination', 'guard_false_positive']
FIX = {
    'data_stale': ('dữ liệu', 'Kiểm tra phiên bản, quan hệ thay thế/bãi bỏ, khoảng ngày và payload hai index.'),
    'retrieval_miss': ('retriever', 'Kiểm tra nhãn; thử candidate_k, trọng số/xếp hạng và ngưỡng min_rrf rồi đo lại.'),
    'wrong_citation': ('prompt', 'Đối chiếu ID với căn cứ đã đưa vào; kiểm tra phiên bản prompt lawvn-demo-chat.'),
    'hallucination': ('prompt', 'Nhờ người duyệt đối chiếu từng nhận định; sửa phiên bản prompt hoặc quy tắc từ chối.'),
    'guard_false_positive': ('guard', 'Đối chiếu từ bị mất và lý do; thu hẹp guard rule, giữ kiểm thử PII/injection.'),
}


def spans(trace):
    return {row['node']: row.get('output', {}) for row in trace.get('spans', [])}


def stale_ids(retrieve):
    return [hit['chunk_id'] for hit in retrieve.get('hits', [])
            if hit.get('explain', {}).get('effective_status') == 'superseded']


def guard_loss(guard, case=None):
    # Injection bị chặn theo thiết kế; chỉ gợi ý false positive nếu có nhãn eval độc lập.
    return (guard.get('action') in {'mask', 'block'} and guard.get('guard_terms_lost', 0) > 0
            and ('prompt_injection' not in guard.get('reasons', []) or bool(case)))


def diagnose(trace, case=None, basis_trace=None):
    original = spans(trace)
    effective = spans(basis_trace) if basis_trace else original
    retrieve, answer = effective.get('retrieve'), effective.get('answer', {})
    guard = original.get('guard', {})
    issues = []

    def add(label, **detail):
        layer, suggestion = FIX[label]
        issues.append({'label': label, 'layer': layer, 'suggestion': suggestion, **detail})

    if retrieve is not None:
        if ids := stale_ids(retrieve):
            add('data_stale', chunk_ids=ids)
        expected = set((case or {}).get('expected_chunk_ids', []))
        top = {hit['chunk_id'] for hit in retrieve.get('hits', [])}
        if expected and not (expected & top):
            ranks = {cid: rank for rank, cid in enumerate(retrieve.get('ranked_chunk_ids', [])[:50], 1)
                     if cid in expected}
            add('retrieval_miss', expected_chunk_ids=sorted(expected), expected_ranks_at_50=ranks,
                top_k=retrieve.get('top_k', len(top)))
    if answer.get('citations_outside_basis', 0):
        add('wrong_citation', outside_basis_count=answer['citations_outside_basis'])
    if guard_loss(guard, case):
        add('guard_false_positive', action=guard['action'], guard_terms_lost=guard['guard_terms_lost'],
            reasons=guard.get('reasons', []))
    return {'trace_id': trace['trace_id'], 'issues': issues, 'eval_id': (case or {}).get('eval_id'),
            'basis_trace_id': basis_trace['trace_id'] if basis_trace else None,
            'has_retrieval_evidence': retrieve is not None,
            'semantic_check': 'manual_only', 'semantic_suggestion': FIX['hallucination'][1]}


def regression_score(label, trace, expected):
    by_node = spans(trace)
    retrieve, answer, guard = (by_node.get(key, {}) for key in ('retrieve', 'answer', 'guard'))
    top = {hit['chunk_id'] for hit in retrieve.get('hits', [])}
    if label == 'data_stale':
        return int(bool(top) and not stale_ids(retrieve))
    if label == 'retrieval_miss':
        relevant = set(expected.get('chunk_ids', []))
        return int(bool(top & relevant)) if relevant else None
    if label == 'wrong_citation':
        return int(answer.get('status') == 'ok' and not answer.get('citations_outside_basis')
                   and bool(answer.get('citations')))
    if label == 'guard_false_positive':
        return int(guard.get('action') in {'allow', 'mask'} and guard.get('guard_terms_lost', 0) == 0)
    return None  # Không chấm ảo tính đúng ngữ nghĩa khi chưa có nhãn người duyệt.
