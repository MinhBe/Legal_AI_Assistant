"""Kiểm chứng chẩn đoán và vòng ghi điểm bằng Langfuse giả."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.agentic_demo import api
from app.agentic_demo.diagnostics import diagnose, regression_score
from app.agentic_demo.feedback import FeedbackStore
from app.agentic_demo.tracing import TraceStore
from app.auth.deps import current_user
from fastapi import FastAPI
from fastapi.testclient import TestClient

TRACE_ID = 'a' * 32
QUESTION = 'Thời gian thử việc tối đa?'


def trace(*spans):
    return {'trace_id': TRACE_ID, 'kind': 'chat', 'status': 'ok',
            'spans': [{'node': node, 'output': output} for node, output in spans]}


@pytest.mark.parametrize('row, case, labels', [
    (trace(('retrieve', {'hits': [{'chunk_id': '27', 'explain': {'effective_status': 'superseded'}}]})),
     None, ['data_stale']),
    (trace(('retrieve', {'hits': [{'chunk_id': 'other'}], 'ranked_chunk_ids': ['other', 'expected']})),
     {'expected_chunk_ids': ['expected']}, ['retrieval_miss']),
    (trace(('answer', {'citations_outside_basis': 1})), None, ['wrong_citation']),
    (trace(('guard', {'action': 'mask', 'guard_terms_lost': 2})), None, ['guard_false_positive']),
    (trace(('guard', {'action': 'block', 'guard_terms_lost': 2})), None, ['guard_false_positive']),
    (trace(('guard', {'action': 'mask', 'guard_terms_lost': 0})), None, []),
])
def test_diagnose(row, case, labels):
    report = diagnose(row, case)
    assert [issue['label'] for issue in report['issues']] == labels
    if labels == ['retrieval_miss']:
        assert report['issues'][0]['expected_ranks_at_50'] == {'expected': 2}
    assert regression_score('hallucination', row, {}) is None


def test_feedback_roles_score_and_local_ledger(tmp_path, monkeypatch):
    monkeypatch.setenv('DEMO_MODE', 'true')
    trace_store = TraceStore(tmp_path / 'traces')
    trace_store.write(trace(('guard', {'action': 'allow'})))
    ledger = FeedbackStore(tmp_path / 'feedback.jsonl')
    langfuse = Mock(base_url='http://localhost:3000')
    langfuse.get_dataset.return_value = SimpleNamespace(id='dataset', project_id='project', items=[], runs=[])
    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[api.get_traces] = lambda: trace_store
    app.dependency_overrides[api.get_feedback] = lambda: ledger
    app.dependency_overrides[api.get_debug_client] = lambda: langfuse
    principal = {'role': 'user', 'username': 'test'}
    app.dependency_overrides[current_user] = lambda: principal
    client = TestClient(app)
    body = {'trace_id': TRACE_ID, 'label': 'wrong_citation', 'note': 'Điều sai; a@example.com',
            'replay_question': QUESTION}
    for role in ('user', 'lawyer', 'admin'):
        principal['role'] = role
        assert client.post('/api/demo/feedback', json=body).status_code == 403
        assert client.get(f'/api/demo/diagnose/{TRACE_ID}').status_code == 403
    assert not ledger.path.exists()
    principal['role'] = 'developer'
    response = client.post('/api/demo/feedback', json=body)
    assert response.status_code == 200
    assert response.json()['langfuse_synced'] is True
    [event] = list(ledger.events())
    assert event['label'] == 'wrong_citation' and 'a@example.com' not in json.dumps(event)
    kwargs = langfuse.score.call_args.kwargs
    assert (kwargs['trace_id'], kwargs['data_type'], kwargs['value']) == (TRACE_ID, 'CATEGORICAL', 'wrong_citation')
    assert 'a@example.com' not in kwargs['comment']
    assert langfuse.create_dataset_item.call_args.kwargs['input']['question'] == QUESTION
    result = client.get(f'/api/demo/diagnose/{TRACE_ID}').json()
    assert result['issues'] == [] and result['semantic_check'] == 'manual_only'
    assert result['reported_labels'] == ['wrong_citation']
    langfuse.create_dataset_item.side_effect = RuntimeError('offline')
    body['label'] = 'hallucination'
    assert client.post('/api/demo/feedback', json=body).json()['langfuse_synced'] is False
    assert len(list(ledger.events())) == 2
    assert 'hallucination' in client.get(f'/api/demo/diagnose/{TRACE_ID}').json()['reported_labels']
    assert client.get('/api/demo/diagnose/' + 'b' * 32).status_code == 404
