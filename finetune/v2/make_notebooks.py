"""Đóng gói notebook thuần JSON, không cần nbformat, không chạy kernel."""
import ast
import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1] / 'backend/app'


def source(rel, names):
    text = (BACKEND / rel).read_text(encoding='utf-8')
    picked = {}
    for node in ast.parse(text).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            targets = {node.name}
        elif isinstance(node, ast.Assign):
            targets = {t.id for target in node.targets for t in ast.walk(target) if isinstance(t, ast.Name)}
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets = {node.target.id}
        else:
            continue
        if names & targets:
            # ast.get_source_segment không gồm decorator @dataclass.
            first = min([node.lineno] + [d.lineno for d in getattr(node, 'decorator_list', [])])
            segment = '\n'.join(text.splitlines()[first - 1:node.end_lineno])
            picked.update({key: segment for key in names & targets})
    assert names <= picked.keys(), (rel, names - picked.keys())
    return '\n\n'.join(dict.fromkeys(picked.values()))


def scorer():
    chunks = ['import json, re, unicodedata\nfrom dataclasses import dataclass\n'
              'from pydantic import BaseModel, StrictStr, ValidationError',
              source('gateway/pii.py', set('TIEN Masked _RE_PLACEHOLDER _RE_KEY _EMAIL_RE _NUM _TIEN_RE '
                     '_STK_RE _CCCD_RE _SDT_RE _SYL _TEN_RE _TEN_STOP _DIACHI_RE _looks_like_address '
                     '_RULES _next_index mask'.split())),
              source('agentic_demo/guard.py', {'sanitize'}),
              source('agentic_demo/generation.py', {'_ID_MARKER', 'citations', 'safe_markdown', 'verify'}),
              source('llm/router.py', {'parse_json'}),
              'def message_usage(_message):\n    return {}  # Chỉ bỏ telemetry provider; không thay logic đọc reply.',
              source('agentic_demo/lc.py', {'LegalReply', '_LABELLED', '_loose_reply', '_MARKER',
                                            '_marked_text', 'parse_reply'}),
              source('agentic_demo/retrieval_types.py', {'TERMS', 'tokens'})]
    text = '\n\n'.join(chunks) + '\n'
    return text + f'SCORER_SHA256 = {hashlib.sha256(text.encode()).hexdigest()!r}\n'


def make(kind, filename, title):
    cells = [{'cell_type': 'markdown', 'metadata': {}, 'source': [title + '\n',
              '\nChỉ chạy private sau khi Minh duyệt; V7 staging, chưa duyệt pháp lý.']}]
    body = (HERE / f'{kind}_cells.py').read_text(encoding='utf-8')
    parts = body.split('# %%')[1:]
    for part in parts:
        payload = scorer() if part.startswith(' SCORER_SNAPSHOT') else part.strip() + '\n'
        compile(payload, f'{filename}/{len(cells)}', 'exec')
        cells.append({'cell_type': 'code', 'metadata': {}, 'execution_count': None, 'outputs': [],
                      'source': payload.splitlines(keepends=True)})
    notebook = {'cells': cells, 'metadata': {'accelerator': 'GPU', 'kernelspec': {
        'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
        'language_info': {'name': 'python', 'file_extension': '.py'}}, 'nbformat': 4, 'nbformat_minor': 4}
    text = json.dumps(notebook, ensure_ascii=False, indent=1) + '\n'
    (HERE / filename).write_text(text, encoding='utf-8', newline='\n')
    (HERE / f'kaggle_{kind}' / filename).write_text(text, encoding='utf-8', newline='\n')


if __name__ == '__main__':
    make('train', 'kaggle_qlora_v2.ipynb', '# K1 — QLoRA Qwen2.5-7B')
    make('eval', 'kaggle_eval_v2.ipynb', '# K1 — So sánh cùng holdout 120 câu')
    shutil.copyfile(HERE.parent / 'export_gguf.py', HERE / 'kaggle_dataset/export_gguf.py')
