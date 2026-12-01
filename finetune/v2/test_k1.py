"""Kiểm local gói K1, không chạy cell tải model, cài gói hay dùng GPU."""
import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from build_eval import sample
from common import EVAL_DIR, ROOT, TRAIN_DIR, guard, labels_by_eval, messages, rows, split_guard, table
from make_notebooks import scorer
from app.agentic_demo.generation import cited_ids, verify
from app.agentic_demo.lc import parse_reply
from langchain_core.messages import AIMessage

HERE = Path(__file__).resolve().parent


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def basis(row):
    return json.loads(row['messages'][1]['content'].split('\nCăn cứ (JSON): ', 1)[1])


def compact(row):
    return row['messages'][1]['content'].split('\nCăn cứ (JSON): ', 1)[0].removeprefix('Yêu cầu: ')


class K1Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train = rows(TRAIN_DIR / 'sft_train.jsonl')
        cls.eval = rows(EVAL_DIR / 'eval_holdout.jsonl')
        cls.raw_eval = table('EVALUATION_DATASET')
        cls.staging = table('TRAINING_STAGING')

    def test_split_and_seed(self):
        sampled, _ = sample(self.raw_eval, labels_by_eval())
        self.assertEqual([r['id'] for r in self.eval], [r['id'] for r in sampled])
        self.assertEqual(len({r['id'] for r in self.eval}), 120)
        self.assertEqual(sum(row['expected_refusal'] for row in self.eval), 30)
        held = [row for row in self.raw_eval if row['benchmark_split'] != 'train']
        exclude = split_guard(held)
        allowed = {r['canonical_id']: r for r in self.staging + self.raw_eval if r['benchmark_split'] == 'train'}
        held_compact = {r['compact'] for r in sampled}
        for r in self.train:
            self.assertFalse(exclude(allowed[r['id'].removesuffix(':counterfactual')]))
            self.assertNotIn(compact(r), held_compact)
        for row, exported in zip(sampled, self.eval, strict=True):
            self.assertEqual(compact(exported), row['compact'])

    def test_training_contract(self):
        self.assertGreater(len(self.train), 0)
        kinds = {r['target_kind'] for r in self.train}
        self.assertEqual(kinds, {'answer', 'v7_refusal', 'counterfactual_refusal'})
        positives = {r['id']: r for r in self.train if r['target_kind'] == 'answer'}
        for row in self.train:
            self.assertEqual([m['role'] for m in row['messages']], ['system', 'user', 'assistant'])
            self.assertEqual(row['messages'][:-1], messages(compact(row), basis(row)))
            ids = {h['chunk_id'] for h in basis(row)}
            reply = json.loads(row['messages'][-1]['content'])
            self.assertTrue(ids)
            self.assertLessEqual(set(reply['citations']), ids)
            self.assertLessEqual(set(cited_ids(reply['answer'])), set(reply['citations']))
            self.assertEqual(bool(reply['citations']), row['target_kind'] == 'answer')
            if row['target_kind'] == 'counterfactual_refusal':
                paired = positives[row['id'].removesuffix(':counterfactual')]
                self.assertEqual(compact(row), compact(paired))
                self.assertFalse(ids & {h['chunk_id'] for h in basis(paired)})

    def test_scorer_parity(self):
        nb = load_json(HERE / 'kaggle_eval_v2.ipynb')
        snapshot = ''.join(nb['cells'][2]['source'])
        self.assertEqual(snapshot, scorer())
        ns = {}
        exec(snapshot, ns)
        exec('from collections import Counter\nfrom statistics import mean, median\nfrom types import SimpleNamespace', ns)
        exec(''.join(nb['cells'][3]['source']), ns)
        bad = '00000000-0000-0000-0000-000000000000'
        for row in self.eval:
            self.assertEqual({h['chunk_id'] for h in row['hits']}, {h['chunk_id'] for h in basis(row)})
            if not row['hits']:
                continue
            cid = row['hits'][0]['chunk_id']
            valid = json.dumps({'answer': f'Theo căn cứ [{cid}].', 'citations': [cid]}, ensure_ascii=False)
            examples = (valid, f'```json\n{valid}\n```', f'answer: ví dụ citations: ["{cid}"]', f'[{cid}]',
                        f'{{"answer": "[{bad}]", "citations": ["{cid}"]}}', 'không phải JSON',
                        '{"answer":"Không đủ căn cứ.","citations":[]}')
            for output in examples:
                want, _ = parse_reply(AIMessage(content=output))
                got, _ = ns['parse_reply'](SimpleNamespace(content=output))
                self.assertEqual(want, got)
                self.assertEqual(verify(want, row['hits'], row['corpus']),
                                 ns['verify'](got, row['hits'], row['corpus']))
            metrics = ns['assess'](row, valid, 1.0, 5)
            self.assertTrue(metrics['valid_citation'])  # chứng minh nguồn không bị mất doc_id
            self.assertTrue(metrics['strict_json'])
            self.assertFalse(ns['assess'](row, f'```json\n{valid}\n```', 1.0, 5)['strict_json'])
            self.assertTrue(ns['assess'](row, examples[-1], 1.0, 5)['explicit_refusal'])

    def test_mask_and_packages(self):
        train = load_json(HERE / 'kaggle_qlora_v2.ipynb')
        ns = {}
        exec(''.join(train['cells'][3]['source']).split('\nrecords =')[0], ns)
        tok = SimpleNamespace(eos_token_id=7, apply_chat_template=lambda _, add_generation_prompt, **kw:
                              [1, 2, 3] if add_generation_prompt else [1, 2, 3, 4, 5, 7, 6])
        self.assertEqual(ns['encode'](self.train[0], tok)['labels'], [-100, -100, -100, 4, 5, 7, -100])
        for kind, filename in (('train', 'kaggle_qlora_v2.ipynb'), ('eval', 'kaggle_eval_v2.ipynb')):
            packaged = HERE / f'kaggle_{kind}'
            config = load_json(packaged / 'kernel-metadata.json')
            self.assertTrue(config['is_private'] and config['enable_gpu'] and config['enable_internet'])
            self.assertEqual(config['code_file'], filename)
            self.assertEqual((packaged / filename).read_bytes(), (HERE / filename).read_bytes())
            for cell in load_json(packaged / filename)['cells']:
                if cell['cell_type'] == 'code':
                    self.assertIsNone(cell['execution_count'])
                    compile(''.join(cell['source']), filename, 'exec')
        self.assertEqual((ROOT / 'finetune/export_gguf.py').read_bytes(), (TRAIN_DIR / 'export_gguf.py').read_bytes())
        self.assertFalse((TRAIN_DIR / 'eval_holdout.jsonl').exists())
        for directory in (TRAIN_DIR, EVAL_DIR):
            self.assertTrue(load_json(directory / 'dataset-metadata.json')['isPrivate'])


if __name__ == '__main__':
    unittest.main()
