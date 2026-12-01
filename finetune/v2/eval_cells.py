# %%
import hashlib
import importlib.metadata as metadata
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from types import SimpleNamespace

HOLDOUT = next(Path('/kaggle/input').rglob('eval_holdout.jsonl'))  # tìm theo tên, không phụ thuộc kiểu mount
TRAIN_RUN = next(p for p in Path('/kaggle/input').rglob('*') if p.is_dir() and p.name == 'lawvn-qlora-v2')  # output train kernel
OUT = Path('/kaggle/working')
assert HOLDOUT.is_file() and (TRAIN_RUN / 'lora/adapter_config.json').is_file()
train = json.loads((TRAIN_RUN / 'train_v2_metrics.json').read_text(encoding='utf-8'))
os.environ['CUDA_VISIBLE_DEVICES'] = '0'
os.environ['WANDB_DISABLED'] = 'true'
versions = train['packages']
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'pydantic>=2,<3', *(
    f'{pkg}=={versions[pkg]}' for pkg in ('transformers', 'accelerate', 'bitsandbytes', 'peft')
)], check=True)

# %% SCORER_SNAPSHOT

# %%
REFUSAL = re.compile(r'không\s+(?:có đủ|đủ|(?:có|tìm thấy)\s+căn cứ|thể\s+(?:trả lời|kết luận|xác định))', re.I)


def strict_json(text):
    def reject(value):
        raise ValueError(value)
    try:
        LegalReply.model_validate(json.loads(text, parse_constant=reject))
        return True
    except ValueError:
        return False


def token_f1(answer, reference):
    a, b = Counter(tokens(answer)), Counter(tokens(reference))
    return 2 * sum((a & b).values()) / max(a.total() + b.total(), 1)


def assess(case, text, seconds, output_tokens):
    reply, _ = parse_reply(SimpleNamespace(content=text))
    verified = verify(reply, case['hits'], case['corpus'])
    answer = sanitize(_ID_MARKER.sub('', reply.get('answer', text))).strip()
    cited = set(reply.get('citations', ()))
    return {'id': case['id'], 'answer': answer, 'citations': reply.get('citations'),
            'strict_json': strict_json(text), 'parsed': bool(reply), 'valid_citation': verified is not None,
            'gold_hit': bool(verified and cited & set(case['expected_chunk_ids'])),
            'explicit_refusal': bool(reply.get('citations') == [] and REFUSAL.search(answer)),
            'graph_refusal': verified is None, 'token_f1': token_f1(answer, case['reference']),
            'latency_s': seconds, 'output_tokens': output_tokens}


def summarize(cases, rows):
    answers = [r for c, r in zip(cases, rows, strict=True) if not c['expected_refusal']]
    refusals = [r for c, r in zip(cases, rows, strict=True) if c['expected_refusal']]
    latencies = sorted(r['latency_s'] for r in rows)
    return {'n': len(rows), 'answerable_n': len(answers), 'refusal_n': len(refusals),
            'strict_json_rate': mean(r['strict_json'] for r in rows),
            'demo_parse_rate': mean(r['parsed'] for r in rows),
            'valid_citation_rate_answerable': mean(r['valid_citation'] for r in answers),
            'citation_gold_hit_rate_answerable': mean(r['gold_hit'] for r in answers),
            'explicit_refusal_rate_expected': mean(r['explicit_refusal'] for r in refusals),
            'explicit_refusal_rate_answerable': mean(r['explicit_refusal'] for r in answers),
            'graph_refusal_rate_expected': mean(r['graph_refusal'] for r in refusals),
            'graph_refusal_rate_answerable': mean(r['graph_refusal'] for r in answers),
            'token_f1': mean(r['token_f1'] for r in rows),
            'latency_s': {'mean': mean(latencies), 'p50': median(latencies),
                          'p95': latencies[(95 * len(rows) - 1) // 100]}}

# %%
import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

assert torch.cuda.is_available()
model_id, revision = train['model'], train['revision']
assert model_id == 'unsloth/Qwen2.5-7B-Instruct-bnb-4bit' and revision
MAX_NEW = 512
cases = [json.loads(line) for line in HOLDOUT.read_text(encoding='utf-8').splitlines()]
assert len(cases) == len({c['id'] for c in cases}) == 120
assert all(c['split'] == 'holdout' for c in cases) and sum(c['expected_refusal'] for c in cases) == 30
tok = AutoTokenizer.from_pretrained(model_id, revision=revision)
base = AutoModelForCausalLM.from_pretrained(model_id, revision=revision, torch_dtype=torch.float16,
                                             device_map={'': 0})
assert getattr(base, 'is_loaded_in_4bit', False), 'Base phải được lượng tử 4-bit như lúc train.'
model = PeftModel.from_pretrained(base, str(TRAIN_RUN / 'lora'), is_trainable=False).eval()
assert model.peft_config['default'].base_model_name_or_path == model_id


def prompt(texts):
    ids = tok.apply_chat_template(texts, tokenize=True, add_generation_prompt=True,
                                  return_dict=False, return_tensors='pt')
    assert ids.shape[1] + MAX_NEW <= model.config.max_position_embeddings, 'Không cắt prompt holdout.'
    return ids


def generate(ids, budget=MAX_NEW):
    ids = ids.to('cuda:0')
    torch.cuda.synchronize()
    start = perf_counter()
    with torch.inference_mode():
        result = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), do_sample=False,
                                max_new_tokens=budget, pad_token_id=tok.pad_token_id, use_cache=True)
    torch.cuda.synchronize()
    seconds = perf_counter() - start
    tokens_out = result[0, ids.shape[1]:].tolist()
    return tok.decode(tokens_out, skip_special_tokens=True), seconds, len(tokens_out)

# %%
inputs = [prompt(c['messages']) for c in cases]
warmup = prompt([{'role': 'user', 'content': 'Chào bạn.'}])
with model.disable_adapter():
    generate(warmup, budget=16)
generate(warmup, budget=16)
paired = {'base': [], 'v2': []}
for index, (case, ids) in enumerate(zip(cases, inputs, strict=True)):
    # Đảo thứ tự chạy theo index để giảm thiên lệch nóng máy. Cùng prompt/budget/hardware.
    def run_base():
        with model.disable_adapter():
            return assess(case, *generate(ids))

    def run_v2():
        return assess(case, *generate(ids))

    for name, run in ([('base', run_base), ('v2', run_v2)] if index % 2 == 0
                      else [('v2', run_v2), ('base', run_base)]):
        paired[name].append(run())
    if (index + 1) % 10 == 0:
        print(f'{index + 1}/{len(cases)} cặp', flush=True)

# %%
examples = ([i for i, c in enumerate(cases) if not c['expected_refusal']][:3] +
            [i for i, c in enumerate(cases) if c['expected_refusal']][:2])
summary = {
    'quality_status': 'STAGING_NOT_GOLD_APPROVED', 'model': model_id, 'revision': revision,
    'train_sha256': train['train_sha256'], 'holdout_sha256': hashlib.sha256(HOLDOUT.read_bytes()).hexdigest(),
    'scorer_sha256': SCORER_SHA256, 'gpu': torch.cuda.get_device_name(), 'max_new_tokens': MAX_NEW,
    'packages': {p: metadata.version(p) for p in ('torch', 'transformers', 'peft', 'bitsandbytes', 'pydantic')},
    'latency_scope': 'GPU generation only; excludes model load, tokenization, transfer and decode to text.',
    'metrics': {name: summarize(cases, values) for name, values in paired.items()},
    'examples': [{**{k: cases[i][k] for k in ('id', 'question', 'reference', 'expected_refusal')},
                  **{name: values[i] for name, values in paired.items()}} for i in examples],
}
(OUT / 'eval_v2_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
(OUT / 'eval_v2_rows.json').write_text(json.dumps(paired, ensure_ascii=False), encoding='utf-8')
print(json.dumps(summary['metrics'], indent=2))
