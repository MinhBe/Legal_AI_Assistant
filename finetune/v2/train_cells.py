# %%
import hashlib
import importlib.metadata as metadata
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path
from statistics import median

TRAIN = next(Path('/kaggle/input').rglob('sft_train.jsonl'))  # Kaggle có thể mount ở /kaggle/input/datasets/<owner>/...
OUT = Path('/kaggle/working')
MODEL = 'unsloth/Qwen2.5-7B-Instruct-bnb-4bit'
MAX_SEQ, EPOCHS, SEED = 2048, 1, 42  # EPOCHS=2 là lựa chọn chạy lại, không chọn theo holdout.
assert TRAIN.is_file(), TRAIN
assert EPOCHS in (1, 2)
os.environ['CUDA_VISIBLE_DEVICES'] = '0'  # một T4; không chạy DDP trong notebook
os.environ['WANDB_DISABLED'] = 'true'
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'unsloth'], check=True)

# %%
from unsloth import FastLanguageModel

import torch
from datasets import Dataset
from huggingface_hub import model_info
from transformers import Trainer, TrainingArguments

assert torch.cuda.is_available()
REVISION = model_info(MODEL).sha
assert REVISION
model, tok = FastLanguageModel.from_pretrained(
    model_name=MODEL, revision=REVISION, max_seq_length=MAX_SEQ,
    dtype=torch.float16, load_in_4bit=True,
)
model = FastLanguageModel.get_peft_model(
    model, r=16, lora_alpha=16, lora_dropout=0, bias='none',
    target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj'],
    use_gradient_checkpointing='unsloth', random_state=SEED,
)
model.print_trainable_parameters()

# %%
def encode(row, tokenizer):
    messages = row['messages']
    assert [m['role'] for m in messages] == ['system', 'user', 'assistant']
    prompt = tokenizer.apply_chat_template(messages[:-1], tokenize=True, return_dict=False,
                                           add_generation_prompt=True)
    full = tokenizer.apply_chat_template(messages, tokenize=True, return_dict=False,
                                          add_generation_prompt=False)
    assert full[:len(prompt)] == prompt and len(full) > len(prompt), 'Chat template không có prefix ổn định.'
    eos = full.index(tokenizer.eos_token_id, len(prompt))  # supervise EOS, không supervise newline sau EOS
    labels = [-100] * len(prompt) + full[len(prompt):eos + 1] + [-100] * (len(full) - eos - 1)
    return {'input_ids': full, 'labels': labels, 'attention_mask': [1] * len(full)}


def collate(features):
    width = max(len(row['input_ids']) for row in features)
    return {key: torch.tensor([row[key] + [pad] * (width - len(row[key])) for row in features])
            for key, pad in [('input_ids', tok.pad_token_id), ('attention_mask', 0), ('labels', -100)]}


records = [json.loads(line) for line in TRAIN.read_text(encoding='utf-8').splitlines()]
features, all_lengths, kept, excluded = [], [], Counter(), []
for row in records:
    feat = encode(row, tok)
    n = len(feat['input_ids'])
    all_lengths.append(n)
    if n <= MAX_SEQ:  # không cắt căn cứ/prompt/target giữa chừng
        features.append(feat)
        kept[row['target_kind']] += 1
    else:
        excluded.append({'id': row['id'], 'tokens': n, 'target_kind': row['target_kind']})
assert kept['answer'] and sum(kept.values()) > kept['answer'], kept
all_lengths.sort()
lengths = {'min': all_lengths[0], 'p50': median(all_lengths),
           'p95': all_lengths[(95 * len(all_lengths) - 1) // 100], 'max': all_lengths[-1]}
print({'qwen_tokens': lengths, 'kept': dict(kept), 'excluded': excluded})

# %%
trainer = Trainer(
    model=model, processing_class=tok, train_dataset=Dataset.from_list(features), data_collator=collate,
    args=TrainingArguments(
        output_dir=str(OUT / 'checkpoints'), seed=SEED, data_seed=SEED,
        per_device_train_batch_size=1, gradient_accumulation_steps=8,
        num_train_epochs=EPOCHS, learning_rate=2e-4, warmup_ratio=0.05,
        optim='adamw_8bit', fp16=False, bf16=False,  # T4: dùng compute dtype fp16 của model 4-bit
        report_to='none', logging_steps=1, save_strategy='epoch', save_total_limit=1,
    ),
)
result = trainer.train()
adapter = OUT / 'lora'
model.save_pretrained(str(adapter))
tok.save_pretrained(str(adapter))
run = {'model': MODEL, 'revision': REVISION, 'epochs': EPOCHS, 'seed': SEED,
       'packages': {p: metadata.version(p) for p in ('unsloth', 'torch', 'transformers', 'peft',
                                                    'accelerate', 'bitsandbytes', 'datasets')},
       'gpu': torch.cuda.get_device_name(), 'train_sha256': hashlib.sha256(TRAIN.read_bytes()).hexdigest(),
       'kept': dict(kept), 'excluded': excluded, 'token_lengths': lengths,
       'training_metrics': result.metrics, 'log_history': trainer.state.log_history}
(OUT / 'train_v2_metrics.json').write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding='utf-8')
print(result.metrics)

# %%
# export_gguf.py trong dataset là bản sao chính xác từ repository; dùng subprocess sau khi giải phóng GPU.
import gc

del trainer, model
gc.collect()
torch.cuda.empty_cache()
export = TRAIN.with_name('export_gguf.py')
subprocess.run([sys.executable, str(export), '--adapter', str(adapter), '--out', str(OUT)], check=True)
ggufs = list((OUT / 'gguf').glob('*.gguf'))
assert len(ggufs) == 1 and 'q4_k_m' in ggufs[0].name.lower(), 'Không xác nhận được GGUF Q4_K_M duy nhất.'
(ggufs[0].parent / 'Modelfile').write_text(f'FROM ./{ggufs[0].name}\nPARAMETER num_ctx 8192\n', encoding='utf-8')
