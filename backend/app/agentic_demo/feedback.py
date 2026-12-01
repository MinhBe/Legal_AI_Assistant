"""Nhật ký phản hồi dev và đồng bộ dataset Langfuse bằng ID ổn định."""
import json
from datetime import UTC, datetime
from threading import Lock
from urllib.parse import quote
from uuid import uuid4

from .guard import sanitize

DATASET = 'lawvn-regressions'


class FeedbackStore:
    def __init__(self, path):
        self.path = path
        self.lock = Lock()

    def add(self, trace_id, label, note, replay_question, case=None):
        case = case or {}
        question = replay_question or case.get('question')
        event = {'feedback_id': uuid4().hex, 'trace_id': trace_id, 'label': label,
                 'note': sanitize(note), 'recorded_at': datetime.now(UTC).isoformat(),
                 'replay_question': sanitize(question) if question else None,
                 'eval_id': case.get('eval_id'), 'expected_chunk_ids': case.get('expected_chunk_ids', [])}
        with self.lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(event, ensure_ascii=False) + '\n')
        return event

    def events(self):
        with self.lock:
            if self.path.exists():
                lines = self.path.read_text(encoding='utf-8').splitlines()
            else:
                lines = []
        yield from (json.loads(line) for line in lines if line)


def ensure_dataset(client):
    try:
        return client.get_dataset(DATASET)
    except Exception as exc:
        if getattr(exc, 'status_code', None) != 404:
            raise
    try:
        return client.create_dataset(DATASET, description='Các lỗi demo do developer gắn nhãn; chưa duyệt pháp lý.')
    except Exception as exc:
        if getattr(exc, 'status_code', None) != 409:
            raise
        return client.get_dataset(DATASET)


def sync_event(client, event):
    key, trace_id = event['feedback_id'], event['trace_id']
    client.create_dataset_item(DATASET, id=key, source_trace_id=trace_id,
                               input={'question': event['replay_question'], 'label': event['label']},
                               expected_output={'chunk_ids': event['expected_chunk_ids']},
                               metadata={'eval_id': event['eval_id']})
    client.score(id=key, name='lawvn_feedback', data_type='CATEGORICAL', value=event['label'],
                 comment=event['note'], trace_id=trace_id)
    client.flush()


def dataset_url(client, dataset, run_id=None):
    path = (f'{client.base_url.rstrip("/")}/project/{quote(dataset.project_id, safe="")}'
            f'/datasets/{quote(dataset.id, safe="")}')
    return f'{path}/runs/{quote(run_id, safe="")}' if run_id else path


def dataset_links(client):
    links = {'dataset_url': None, 'dataset_run_url': None}
    if client is None:
        return links
    try:
        dataset = client.get_dataset(DATASET)
        links['dataset_url'] = dataset_url(client, dataset)
        run = next(iter(dataset.runs or []), None)
        if run:
            links['dataset_run_url'] = dataset_url(client, dataset, client.get_dataset_run(DATASET, run).id)
    except Exception:  # noqa: BLE001 - không lộ lỗi dịch vụ.
        return links
    return links
