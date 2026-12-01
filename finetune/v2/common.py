"""Chuẩn bị dữ liệu K1 bằng đúng đường truy xuất local của demo; không gọi LLM."""
import ast
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unicodedata
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / 'data/demo'
TRAIN_DIR = Path(__file__).resolve().parent / 'kaggle_dataset'
EVAL_DIR = DEMO / 'ft_v2_holdout'
QUALITY = 'STAGING_NOT_GOLD_APPROVED'
SEED = 42
SOURCE_KEYS = ('doc_id', 'doc_title', 'provision_ref')
sys.path.insert(0, str(ROOT / 'backend'))

from app.agentic_demo.generation import rag_input, select_hits  # noqa: E402
from app.agentic_demo.guard import guard, sanitize  # noqa: E402
from app.agentic_demo.lc import LawRetriever, hit_from_doc  # noqa: E402
from app.agentic_demo.prompts import PROMPTS  # noqa: E402
from app.agentic_demo.retriever import HybridRetriever, LocalE5, make_store  # noqa: E402


def graph_min_rrf():
    # Đọc hằng số của graph mà không import các node khác đang được sửa.
    path = ROOT / 'backend/app/agentic_demo/graph.py'
    node = next(n for n in ast.parse(path.read_text(encoding='utf-8')).body
                if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'MIN_RRF'
                                                     for t in n.targets))
    return ast.literal_eval(node.value)


MIN_RRF = graph_min_rrf()


def rows(path):
    with path.open(encoding='utf-8') as stream:
        return [json.loads(line) for line in stream if line.strip()]


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == '.jsonl':
        text = '\n'.join(json.dumps(row, ensure_ascii=False) for row in data)
    else:
        text = json.dumps(data, ensure_ascii=False, indent=2)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(text + '\n', encoding='utf-8', newline='\n')
    tmp.replace(path)


def table(name):
    return rows(DEMO / 'input' / f'{name}.jsonl')


def norm(text):
    return ' '.join(re.findall(r'[^\W_]+', unicodedata.normalize('NFKC', text).casefold()))


def question(record):
    return record.get('question') or record.get('query') or ''


def variants(row):
    return {q for r in [row['record'], row.get('original') or {},
                        *(o['original'] for o in row.get('origin_rows', []))]
            if (q := question(r))}


def fingerprints(row):
    return {row[key] for key in ('canonical_id', 'question_group', 'query_fingerprint') if row.get(key)}


def split_guard(excluded):
    """Không chỉ so hai split export: khóa cả biến thể V7 và câu compact của graph."""
    excluded_ids = set().union(*(fingerprints(row) for row in excluded))
    excluded_q = set().union(*(variants(row) for row in excluded))
    blocked = {norm(q) for q in excluded_q} | {guard(q).compact_query for q in excluded_q}
    blocked.discard('')

    def overlaps(row):
        return bool(fingerprints(row) & excluded_ids or any(
            norm(q) in blocked or guard(q).compact_query in blocked for q in variants(row)))
    return overlaps


def labels_by_eval():
    return {row['eval_id']: row for row in rows(DEMO / 'corpus/eval.jsonl')}


def qa_labels():
    mapping = defaultdict(set)
    for edge in rows(DEMO / 'corpus/kg_edges.jsonl'):
        if edge['type'] == 'SUPPORTS_CHUNK':
            mapping[edge['source']].add(edge['target'])
    return mapping


def expected_qa(row, evidence):
    return set().union(*(evidence[target] for link in row['normalized_references']
                         if link['field'] in {'expected_evidence_ids', 'supporting_evidence_ids'}
                         and link['status'] == 'RESOLVED' for target in link['target_canonical_ids']))


def expected_refusal(record):
    action = str(record.get('expected_action') or record.get('expected_behavior') or '').upper()
    ability = str(record.get('expected_answerability') or record.get('answerability') or '').upper()
    kind = str(record.get('test_type') or '').upper()
    if record.get('expected_abstention') is True or action in {'ABSTAIN', 'EXPECTED_ABSTENTION'}:
        return True
    if action in {'ANSWER', 'ANSWER_CONDITIONAL', 'CONDITIONAL', 'CONDITIONAL_ANSWER'}:
        return False
    if ability in {'ABSTAIN', 'ABSTAIN_CASE_DECISION', 'NEEDS_INFORMATION', 'INSUFFICIENT_INFORMATION'}:
        return True
    if record.get('expected_abstention') is False or ability.startswith('ANSWER') or ability in {
        'CONDITIONAL', 'CONDITIONAL_ANSWER', 'PROVISIONAL', 'RETRIEVE_PROVISION', 'PARTIAL_ANSWER',
    }:
        return False
    if not action and kind in {'ABSTENTION', 'TEMPORAL_ABSTENTION', 'MISSING_INFORMATION'}:
        return True
    return None


def reference(record):
    value = record.get('expected_answer') or record.get('expected_answer_or_abstention') or record.get('answer')
    return sanitize(value).strip() if isinstance(value, str) else ''


def messages(compact, hits):
    values = rag_input(compact, hits)
    return [{'role': 'system', 'content': PROMPTS['chat'][0][1]},
            {'role': 'user', 'content': PROMPTS['chat'][1][1].format(**values)}]


@contextmanager
def local_retrieval():
    """Mở bản sao index, không dùng QDRANT_URL/.env, không chạm lock index của job khác."""
    from qdrant_client import QdrantClient

    index = DEMO / 'qdrant'
    chunks_path = DEMO / 'corpus/chunks.jsonl'
    chunks = rows(chunks_path)
    encoder = LocalE5()
    with tempfile.TemporaryDirectory(prefix='k1-index-', dir=DEMO) as temp:
        shutil.copytree(index, Path(temp) / 'copy', ignore=shutil.ignore_patterns('.lock'))
        client = QdrantClient(path=str(Path(temp) / 'copy'))
        try:
            hybrid = HybridRetriever(chunks, make_store(client, encoder))
            law = LawRetriever(hybrid=hybrid)
            yield hybrid.chunks, law, {'top_k': law.k, 'min_rrf': MIN_RRF,
                'corpus_sha256': hashlib.sha256(chunks_path.read_bytes()).hexdigest(),
                'e5_sha256': encoder.artifact_hashes, 'prompt': 'lawvn-demo-chat (local fallback)',
                'temporal_mode': os.getenv('TEMPORAL_MODE', 'current')}
        finally:
            client.close()


def retrieve(law, compact):
    return select_hits(map(hit_from_doc, law.invoke(compact)), MIN_RRF)


def source(hit):
    return {k: hit[k] for k in SOURCE_KEYS if k in hit}


def token_stats(data, tokenizer_dir=None):
    if tokenizer_dir:
        from transformers import AutoTokenizer

        tok = AutoTokenizer.from_pretrained(tokenizer_dir, local_files_only=True)
        count = lambda msg: len(tok.apply_chat_template(msg, tokenize=True, return_dict=False))
        kind = 'Qwen local chat template (verify supplied tokenizer identity)'
    else:
        from tokenizers import Tokenizer

        tok = Tokenizer.from_file(str(ROOT / 'data/models/semantic-e5-small/tokenizer.json'))
        tok.no_truncation()
        tok.no_padding()
        count = lambda msg: len(tok.encode(''.join(
            f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in msg)).ids)
        kind = 'E5 proxy, not exact Qwen; exact lengths computed on Kaggle'
    lengths = sorted(count(row['messages']) for row in data)
    return {'kind': kind, 'min': min(lengths), 'p50': median(lengths),
            'p95': lengths[(95 * len(lengths) - 1) // 100], 'max': max(lengths),
            'over_2048': sum(n > 2048 for n in lengths)}
