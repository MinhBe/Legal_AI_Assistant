"""Unicorn (tunnel đã kiểm) → GLM → MiniMax; DeepSeek chỉ qua DAHL."""
import asyncio
import os
import secrets
import re
from functools import lru_cache
from time import monotonic

import httpx

from app.legal_b.local_model_catalog import (
    DAHL_BASE,
    DAHL_MODELS,
    UNICORN_WIRE,
    ModelId,
)
from app.v55_cloud_rag import connect

TUNNEL = re.compile(r'https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.trycloudflare\.com')


@lru_cache(maxsize=1)
def _unicorn_bucket(_bucket):
    with connect() as db:
        row = db.execute("SELECT value FROM agentic_demo.runtime_config WHERE key='unicorn_endpoint'").fetchone()
    return row[0] + '/v1' if row and TUNNEL.fullmatch(row[0]) else None


def unicorn_endpoint():
    # Mỗi process đọc lại tối đa 30 giây sau khi cấu hình đổi, kể cả giá trị None.
    return _unicorn_bucket(int(monotonic() // 30))


def dahl_keys():
    keys = [re.sub(r'^(?:export\s+)?DAHL_[A-Z0-9_]+\s*=\s*', '', line.strip()).strip('"\'')
            for line in os.getenv('DAHL_TOKENS', '').replace(',', '\n').splitlines()
            if not line.lstrip().startswith('#')]
    return tuple(dict.fromkeys(k for k in keys if re.fullmatch(r'[\x21-\x7e]{12,1024}', k)))


def models():
    unicorn = bool(os.getenv('LAWVN_UNICORN_KEY') and unicorn_endpoint())
    dahl = bool(dahl_keys())
    return [{ 'id': model, 'label': 'Unicorn-R3 (Kaggle)' if model == ModelId.UNICORN else DAHL_MODELS[model],
             'status': 'configured' if (unicorn if model == ModelId.UNICORN else dahl) else 'offline',
             'default': model == (ModelId.UNICORN if unicorn else ModelId.GLM)} for model in ModelId]


class ProviderUnavailable(RuntimeError):
    pass


async def complete(messages, requested, endpoint):
    candidates = []
    if requested == ModelId.UNICORN and endpoint and (key := os.getenv('LAWVN_UNICORN_KEY')):
        candidates.append((ModelId.UNICORN, endpoint, UNICORN_WIRE, key, 25))
    # GLM free hay 429 (hết suất) nên rơi tiếp DeepSeek/MiniMax qua DAHL; MiniMax suy luận chậm (~30 s).
    chain = {ModelId.UNICORN: (ModelId.GLM, ModelId.DEEPSEEK, ModelId.MINIMAX),
             ModelId.GLM: (ModelId.GLM, ModelId.DEEPSEEK, ModelId.MINIMAX),
             ModelId.DEEPSEEK: (ModelId.DEEPSEEK, ModelId.GLM, ModelId.MINIMAX),
             ModelId.MINIMAX: (ModelId.MINIMAX, ModelId.DEEPSEEK)}[requested]
    keys = dahl_keys()
    if keys:
        start = secrets.randbelow(len(keys))
        candidates.extend((m, DAHL_BASE, DAHL_MODELS[m], keys[(start + i) % len(keys)], 40)
                          for i, m in enumerate(chain))
    # httpx mặc định timeout 5 s: quá ngắn cho câu trả lời RAG, để asyncio.timeout(deadline) quyết định.
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False,
                                 timeout=httpx.Timeout(60.0, connect=8.0)) as client:
        for model, base, wire, key, deadline in candidates:
            try:
                async with asyncio.timeout(deadline):
                    response = await client.post(base + '/chat/completions',
                        headers={'Authorization': f'Bearer {key}'},
                        json={'model': wire, 'messages': messages, 'stream': False,
                              'max_tokens': 4096, 'temperature': 0.1, 'reasoning_effort': 'low'})
                    response.raise_for_status()
                    reply = response.json()['choices'][0]['message']['content']
                    if isinstance(reply, str) and reply.strip():
                        return reply, model
            except (TimeoutError, httpx.HTTPError, KeyError, TypeError, ValueError, IndexError) as exc:
                status = getattr(getattr(exc, 'response', None), 'status_code', None)
                print(f'llm_fallback model={model.value} error={type(exc).__name__} status={status}', flush=True)
                continue
    raise ProviderUnavailable('Tuyến trả lời đang bận hoặc chưa cấu hình.')
