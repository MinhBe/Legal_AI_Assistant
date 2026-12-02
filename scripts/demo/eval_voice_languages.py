"""So recall@5 VI/EN trên 30 câu holdout có cùng nhãn, không đo chất lượng tư vấn."""
import json
import random
import sys
from time import perf_counter

from build_corpus import DEMO, ROOT, jsonl

sys.path.insert(0, str(ROOT / 'backend'))

from app.agentic_demo.guard import guard  # noqa: E402
from app.agentic_demo.lang import sparse_keywords  # noqa: E402
from app.agentic_demo.llm import chat_model  # noqa: E402
from app.agentic_demo.retriever import HybridRetriever, LocalE5, connect_qdrant, make_store  # noqa: E402
from app.agentic_demo.translation import Translator  # noqa: E402

OUTPUT = DEMO / 'eval/holdout_en30.jsonl'
N = 30
SEED = 2026


def translate(cases):
    model = chat_model()
    route = model.bind(response_format={'type': 'json_object'})
    translations = {}
    for index in range(0, N, 5):
        batch = cases[index:index+5]
        original = {row['eval_id']: guard(row['question']).masked_text for row in batch}
        if not all(original.values()):
            raise RuntimeError('Guard chặn một câu trong holdout; không gửi model.')
        response = route.invoke([
            ('system', 'Translate each Vietnamese question to natural English without answering it. '
             'Keep all facts, numbers and placeholders unchanged. Return a JSON object keyed by '
             'the exact same IDs, with each translation as a string. No markdown.'),
            ('human', json.dumps(original, ensure_ascii=False)),
        ])
        result = json.loads(response.content)
        if (not isinstance(result, dict) or result.keys() != original.keys()
                or not all(isinstance(value, str) and 0 < len(value.strip()) <= 6000 for value in result.values())):
            raise RuntimeError(f'Batch {1+index//5}: JSON dịch sai cấu trúc.')
        translations.update(result)
        print(f'Translated: {len(translations)}/{N}', flush=True)
    output = [{'eval_id': row['eval_id'], 'question': translations[row['eval_id']], 'split': 'holdout',
               'expected_chunk_ids': row['expected_chunk_ids'], 'translation_model': model.model_name} for row in cases]
    OUTPUT.parent.mkdir(exist_ok=True, parents=True)
    OUTPUT.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in output), encoding='utf-8')
    return output


def evaluate(retriever, cases, *, english, translator=None):
    totals = dict(dense=0.0, hybrid=0.0)
    statuses = {}
    if translator:
        totals['hybrid_translated'] = 0.0
    for row in cases:
        checked = guard(row['question'])
        query = checked.compact_query
        sparse = (sparse_keywords(query) or None) if english else None
        rankings = retriever.rankings(query, k=5, sparse_query=sparse)
        if translator:
            translated, meta = translator.invoke(checked.masked_text, 'en', 'eval')
            status = meta['status']
            statuses[status] = statuses.get(status, 0) + 1
            rankings['hybrid_translated'] = (retriever.search(translated, k=5) if translated else rankings['hybrid'])
            print(f"Evaluated EN: {sum(statuses.values())}/{len(cases)} ({status})", flush=True)
        expected = set(row['expected_chunk_ids'])
        for mode in totals:
            totals[mode] += len(expected & {hit['chunk_id'] for hit in rankings[mode]}) / len(expected)
    result = {mode: round(value / len(cases), 5) for mode, value in totals.items()}
    return {**result, 'translation_status': statuses} if translator else result


def main():
    start = perf_counter()
    labelled = sorted((row for row in jsonl(DEMO / 'corpus/eval.jsonl')
                       if row['split'] == 'holdout' and row['expected_chunk_ids']), key=lambda row: row['eval_id'])
    cases = random.Random(SEED).sample(labelled, N)
    en = list(jsonl(OUTPUT)) if OUTPUT.exists() else translate(cases)
    if [(r['eval_id'], r['expected_chunk_ids']) for r in cases] != [(r['eval_id'], r['expected_chunk_ids']) for r in en]:
        raise RuntimeError('Tập EN không ghép đúng câu và nhãn VI.')
    encoder = LocalE5()
    client = connect_qdrant()
    try:
        retriever = HybridRetriever(list(jsonl(DEMO / 'corpus/chunks.jsonl')), make_store(client, encoder))
        model = chat_model()
        print(json.dumps({'n': N, 'seed': SEED, 'translation_model': model.model_name,
                          'VI': evaluate(retriever, cases, english=False),
                          'EN': evaluate(retriever, en, english=True, translator=Translator(model)),
                          'EN_without_glossary': evaluate(retriever, en, english=False),
                          'seconds': round(perf_counter() - start, 1)}, indent=2))
    finally:
        client.close()


if __name__ == '__main__':
    main()
