"""Tạo SFT V7 từ split train; không chọn đáp án bằng mô hình."""
import argparse
import json
from collections import Counter

from common import (QUALITY, TRAIN_DIR, expected_qa, expected_refusal, fingerprints, guard,
                    labels_by_eval, local_retrieval, messages, norm, qa_labels, question, reference,
                    retrieve, split_guard, table, token_stats, write)
from app.agentic_demo.generation import INSUFFICIENT, cited_ids


def answer_row(row, compact, hits, ids, answer, origin, reason):
    assert set(ids) <= {hit['chunk_id'] for hit in hits}
    assert set(cited_ids(answer)) <= set(ids)
    target = json.dumps({'answer': answer, 'citations': ids}, ensure_ascii=False)
    return {'id': row['canonical_id'], 'origin': origin, 'quality_status': QUALITY,
            'target_kind': reason, 'messages': messages(compact, hits) + [
                {'role': 'assistant', 'content': target}]}


def assemble(qa, staging, evaluation, eval_labels, evidence, search):
    qa_by_id = {row['canonical_id']: row for row in qa}
    blocked = split_guard([r for r in evaluation if r.get('benchmark_split') != 'train'] + [
        r for r in qa if r.get('benchmark_split') == 'holdout' or any(
            str(r['record'].get(k, '')).lower().startswith('holdout') for k in ('split', 'dataset_split'))])
    candidates = [(r, qa_by_id[r['canonical_id']], 'TRAINING_STAGING+LEGAL_QA') for r in staging
                  if r.get('benchmark_split') == 'train']
    candidates.extend((r, r, 'EVALUATION_DATASET') for r in evaluation if r.get('benchmark_split') == 'train')
    counts, result, seen, seen_ids, positives = Counter(), [], set(), set(), []
    for split_row, row, origin in candidates:
        record = row['record']
        if blocked(row) or blocked(split_row):
            counts['split_overlap'] += 1
            continue
        if (record.get('training_allowed') is False or record.get('training_ingestion_allowed') is False
                or record.get('do_not_train') is True):
            counts['explicit_no_train'] += 1
            continue
        if (labels := eval_labels.get(row['canonical_id'])) and labels['split'] != 'train':
            raise ValueError('Split train không khớp corpus/eval.jsonl.')
        expected = set(labels['expected_chunk_ids']) if labels else expected_qa(row, evidence)
        refuse = expected_refusal(record)
        target = reference(record)
        guarded = guard(question(record))
        compact = guarded.compact_query
        if not compact or guarded.action == 'block' or not norm(compact):
            counts['guard_skip'] += 1
            continue
        keys = fingerprints(row) | fingerprints(split_row)
        if compact in seen or seen_ids & keys:
            counts['duplicate_train'] += 1
            continue
        if refuse is None or (not refuse and (not target or not expected or cited_ids(target))):
            counts['missing_or_ambiguous_label'] += 1
            continue
        hits = search(compact)
        ids = [hit['chunk_id'] for hit in hits if hit['chunk_id'] in expected]
        if not hits or (not refuse and not ids) or (refuse and ids):
            # Không giả định retrieval miss là nhãn từ chối và không ép đưa nhãn vàng vào prompt.
            counts['basis_label_gate'] += 1
            continue
        seen.add(compact)
        seen_ids.update(keys)
        answer = INSUFFICIENT if refuse else target + ' ' + ' '.join(f'[{cid}]' for cid in ids)
        result.append(answer_row(row, compact, hits, ids, answer, origin, 'v7_refusal' if refuse else 'answer'))
        if not refuse:
            positives.append((row, origin, compact, hits, expected))

    # Tạo tối đa một đối chứng cho mỗi bốn ca trả lời. Căn cứ donor là top-k truy xuất
    # thật của câu train khác, khác văn bản/ID và ít từ chung; đây là heuristic, chưa duyệt tay.
    def docs(hits):
        return {norm(h['doc_title']) for h in hits}

    for row, origin, compact, hits, expected in positives[::4]:
        words = set(compact.split())
        alt = next((other for _, _, query, other, gold in reversed(positives)
                    if not (({h['chunk_id'] for h in hits} | expected) & ({h['chunk_id'] for h in other} | gold))
                    and not (docs(hits) & docs(other)) and len(words & set(query.split())) <= 1), None)
        if alt:
            item = answer_row(row, compact, alt, [], INSUFFICIENT, origin, 'counterfactual_refusal')
            item['id'] += ':counterfactual'
            result.append(item)
    return result, counts


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--tokenizer-dir', help='Thư mục tokenizer Qwen đã có local; không tải mạng')
    args = cli.parse_args()
    with local_retrieval() as (_, law, retrieval):
        data, skipped = assemble(table('LEGAL_QA'), table('TRAINING_STAGING'), table('EVALUATION_DATASET'),
                                 labels_by_eval(), qa_labels(), lambda q: retrieve(law, q))
    counts = Counter(row['target_kind'] for row in data)
    if not counts['answer'] or not any(key.endswith('refusal') for key in counts):
        raise ValueError('SFT cần cả ca trả lời và từ chối.')
    result = {'quality_status': QUALITY, 'rows': len(data), 'counts': counts,
              'by_origin': Counter(row['origin'] for row in data),
              'refusal_rate': (len(data) - counts['answer']) / len(data), 'skipped': skipped,
              'lengths': token_stats(data, args.tokenizer_dir), 'retrieval': retrieval}
    write(TRAIN_DIR / 'sft_train.jsonl', data)
    write(TRAIN_DIR / 'sft_stats.json', result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
