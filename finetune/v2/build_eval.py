"""Cố định 120 ca holdout V7, không đổi căn cứ giữa base và v2."""
import argparse
import json
import random
from collections import Counter

from common import (EVAL_DIR, QUALITY, SEED, expected_refusal, guard, labels_by_eval, local_retrieval,
                    messages, question, reference, retrieve, source, table, token_stats, write)

SIZE = 120
REFUSALS = 30


def sample(evaluation, labels):
    pools = {False: [], True: []}
    keys = set()
    for row in sorted(evaluation, key=lambda r: r['canonical_id']):
        if row.get('benchmark_split') != 'holdout':
            continue
        label = labels[row['canonical_id']]
        if label['split'] != 'holdout':
            raise ValueError('Split holdout không khớp corpus/eval.jsonl.')
        record = row['record']
        checked = guard(question(record))
        gold = reference(record)
        refuse = expected_refusal(record)
        group = row.get('question_group') or row.get('query_fingerprint')
        compact = checked.compact_query
        if checked.action == 'block' or not compact or not gold or refuse is None or (
                not refuse and not label['expected_chunk_ids']) or compact in keys or (group and group in keys):
            continue
        keys.add(compact)
        if group:
            keys.add(group)
        pools[refuse].append({'id': row['canonical_id'], 'split': 'holdout', 'question': checked.masked_text,
                              'compact': compact, 'reference': gold, 'expected_refusal': refuse,
                              'expected_chunk_ids': label['expected_chunk_ids']})
    rng = random.Random(SEED)
    cases = rng.sample(pools[False], SIZE - REFUSALS) + rng.sample(pools[True], REFUSALS)
    rng.shuffle(cases)
    return cases, {str(k).lower(): len(v) for k, v in pools.items()}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--tokenizer-dir', help='Thư mục tokenizer Qwen đã có local; không tải mạng')
    args = cli.parse_args()
    cases, pools = sample(table('EVALUATION_DATASET'), labels_by_eval())
    counts = Counter()
    with local_retrieval() as (chunks, law, retrieval):
        for case in cases:
            compact = case.pop('compact')
            hits = retrieve(law, compact)
            case['messages'] = messages(compact, hits)
            case['hits'] = [dict(chunk_id=h['chunk_id'], **source(h)) for h in hits]
            case['corpus'] = {cid: {**source(chunks[cid]), 'sources': [source(s) for s in chunks[cid]['sources']]}
                              for h in hits if (cid := h['chunk_id'])}
            counts['empty_basis'] += not hits
            counts['answer_has_gold_in_basis'] += (not case['expected_refusal'] and bool(
                set(case['expected_chunk_ids']) & case['corpus'].keys()))
            counts['hits_missing_doc_id'] += sum('doc_id' not in hit for hit in hits)
    stats = {'quality_status': QUALITY, 'seed': SEED, 'rows': SIZE, 'refusals': REFUSALS,
             'eligible_pools': pools, 'counts': counts, 'lengths': token_stats(cases, args.tokenizer_dir),
             'retrieval': retrieval}
    write(EVAL_DIR / 'eval_holdout.jsonl', cases)
    write(EVAL_DIR / 'eval_stats.json', stats)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
