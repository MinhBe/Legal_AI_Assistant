"""Chạy lại dataset lỗi demo và liên kết từng trace với Langfuse dataset run."""
import argparse
import json
import os
import sys
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))

from app.agentic_demo.diagnostics import regression_score
from app.agentic_demo.feedback import (
    DATASET,
    FeedbackStore,
    dataset_url,
    ensure_dataset,
    sync_event,
)
from app.agentic_demo.graph import DemoGraphs
from app.agentic_demo.llm import chat_model
from app.agentic_demo.obs import demo_client
from app.agentic_demo.retriever import HybridRetriever, LocalE5
from app.agentic_demo.runtime import rows, traces
from app.agentic_demo.vector_store import open_dense_store
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class BasisStub(BaseChatModel):
    """Chọn căn cứ đầu, không mô phỏng chất lượng trả lời pháp lý."""

    @property
    def _llm_type(self):
        return 'r2-basis-stub'

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        basis = json.loads(messages[-1].content.rsplit('\nCăn cứ (JSON): ', 1)[1])
        key = basis[0]['chunk_id']
        output = json.dumps({'answer': f'Căn cứ mẫu [{key}].', 'citations': [key]})
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=output))])


def run_dataset(client, dataset, demo, run_name, llm_kind):
    items = sorted(dataset.items, key=lambda item: item.id)
    cohort = json.dumps([(item.id, item.input, item.expected_output) for item in items], sort_keys=True)
    signature = sha256(cohort.encode()).hexdigest()
    metadata = {'llm': llm_kind, 'temporal_mode': os.getenv('TEMPORAL_MODE', 'current'),
                'dataset_items_sha256': signature}
    report = {**metadata, 'dataset': DATASET, 'run': run_name, 'total': len(items), 'items': []}
    for item in items:
        inp = item.input or {}
        question, label = inp.get('question'), inp.get('label')
        outcome = {'item_id': item.id, 'label': label, 'score': None}
        report['items'].append(outcome)
        if not question:
            outcome['status'] = 'missing_anonymized_repro'
            continue
        try:
            result = demo.chat(question, scope=f'regression:{run_name}:{item.id}', role='evaluator')
            trace_id = result['trace_id']
            score = regression_score(label, demo.traces.get(trace_id), item.expected_output or {})
            client.score(name='regression_scorable', value=int(score is not None), trace_id=trace_id)
            if score is not None:
                client.score(name='regression_pass', value=score, trace_id=trace_id)
            client.flush()
            item.link(None, run_name=run_name, trace_id=trace_id, run_metadata=metadata)
            outcome.update(trace_id=trace_id, score=score, status='scored' if score is not None else 'manual_review')
        except Exception as exc:  # noqa: BLE001 - không ghi prompt/lỗi nhà cung cấp ra CLI.
            outcome.update(status='error', error_type=type(exc).__name__)
    report['scored'] = sum(row['score'] is not None for row in report['items'])
    report['passed'] = sum(row['score'] == 1 for row in report['items'])
    report['pass_rate'] = report['passed'] / report['scored'] if report['scored'] else None
    report['dataset_url'] = dataset_url(client, dataset)
    try:
        run_id = client.get_dataset_run(DATASET, run_name).id
        report['dataset_run_url'] = dataset_url(client, dataset, run_id)
    except Exception:  # noqa: BLE001 - có thể chưa có lượt chạy nếu toàn bộ thiếu câu tái hiện.
        report['dataset_run_url'] = None
    return report


class Blocked(RuntimeError):
    """Lý do chặn an toàn để báo qua CLI."""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', help='Tên run phân biệt trước/sau; không dùng lại tên.')
    parser.add_argument('--fake-llm', action='store_true')
    args = parser.parse_args()
    client = demo_client()
    if client is None or not client.auth_check():
        raise Blocked('Langfuse local chưa bật hoặc chưa xác thực.')
    ensure_dataset(client)
    dataset = client.get_dataset(DATASET)
    if args.run and args.run in (dataset.runs or []):
        raise Blocked('Tên run đã tồn tại.')
    # Đồng bộ idempotent các phản hồi local, kể cả score nếu lần gửi trước chỉ ghi được item.
    for event in FeedbackStore(ROOT / 'data/demo/feedback.jsonl').events():
        sync_event(client, event)
    dataset = client.get_dataset(DATASET)
    stub = args.fake_llm or not os.getenv('DEMO_LLM_KEYS_DIR')
    model = BasisStub() if stub else chat_model()
    if not stub and ('deepseek' in model.model_name.lower() or 'deepseek' in str(model.openai_api_base).lower()):
        raise Blocked('Không chạy hồi quy bằng DeepSeek; chọn mô hình DAHL khác.')
    encoder = LocalE5()
    store, close = open_dense_store(encoder)
    try:
        demo = DemoGraphs(HybridRetriever(rows('chunks.jsonl'), store), model, traces().path)
        name = args.run or datetime.now(UTC).strftime('r2-%Y%m%dT%H%M%SZ-') + uuid4().hex[:6]
        report = run_dataset(client, dataset, demo, name, 'stub' if stub else 'DAHL')
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return int(any(row['status'] == 'error' for row in report['items']))
    finally:
        close()


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001 - giữ lỗi nhà cung cấp ngoài stdout.
        message = str(exc) if isinstance(exc, Blocked) else type(exc).__name__
        print(f'BLOCKED: {message}', file=sys.stderr)
        raise SystemExit(1) from None
