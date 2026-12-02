import hashlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from app.agentic_demo import llm
from app.agentic_demo import llm_routing as routing
from app.agentic_demo.lc import parse_reply
from app.agentic_demo.tracing import Trace, TraceStore
from langchain_core.messages import AIMessage
from openai import APIStatusError

SCRIPT = Path(__file__).resolve().parents[2] / 'scripts/demo/kaggle_endpoint.py'
SPEC = importlib.util.spec_from_file_location('endpoint_cli', SCRIPT)
cli = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cli)


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    for name in ('DEMO_PRIMARY_LLM_URL', 'DEMO_PRIMARY_LLM_MODEL', 'DEMO_PRIMARY_LLM_KEY_ENV',
                 'DEMO_FALLBACK_LLM_URL', 'DEMO_FALLBACK_LLM_MODEL', 'DEMO_FALLBACK_LLM_KEY_ENV',
                 'DEMO_LLM_MODEL_OVERRIDE', 'DEMO_FALLBACK_ONLY', 'DEMO_LLM_LOCAL_ONLY', 'LAWVN_UNICORN_KEY'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(routing, 'ENDPOINT_FILE', tmp_path / 'endpoint.conf')
    monkeypatch.setattr(routing, '_health_entry', None)


@pytest.mark.parametrize('features', ['', ' features=llm,asr,ocr'])
def test_parse_and_load_endpoint(monkeypatch, tmp_path, capsys, features):
    key = 'a1' * 32  # synthetic fixture
    monkeypatch.setenv('LAWVN_UNICORN_KEY', key)
    fingerprint = hashlib.sha256(key.encode()).hexdigest()[:8]
    log = tmp_path / 'serve.log'
    line = f'312.6s 42 LAWVN_ENDPOINT url=https://demo.trycloudflare.com key_sha256={fingerprint}'
    line += features
    log.write_text('startup\n' + line + '\n', encoding='utf-16')
    assert cli.main(log, routing.ENDPOINT_FILE) == 0
    assert key not in capsys.readouterr().out
    assert key not in routing.ENDPOINT_FILE.read_text()
    assert routing.primary_endpoint() == ('https://demo.trycloudflare.com/v1', 'unicorn-r3', key)
    with pytest.raises(ValueError):
        cli.parse_endpoint(line + '\n' + line, key)
    with pytest.raises(ValueError):
        cli.parse_endpoint(line.replace('.trycloudflare.com', '.deepseek.com'), key)
    with pytest.raises(ValueError):
        cli.parse_endpoint(line, 'b2' * 32)


def test_health_cache_includes_failure(monkeypatch):
    now = [0]
    calls = []
    monkeypatch.setattr(routing, 'monotonic', lambda: now[0])
    monkeypatch.setenv('LAWVN_UNICORN_KEY', 'stub')

    def get(url, **kwargs):
        calls.append(url)
        assert kwargs == {'timeout': 3, 'follow_redirects': False, 'trust_env': False,
                          'headers': {'Authorization': 'Bearer stub'}}
        return httpx.Response(503 if len(calls) == 1 else 200, json={'status': 'degraded', 'llm': 'ok'})

    monkeypatch.setattr(routing.httpx, 'get', get)
    url = 'https://demo.trycloudflare.com/v1'
    assert not routing.primary_healthy(url)
    now[0] = 29
    assert not routing.primary_healthy(url) and len(calls) == 1
    now[0] = 30
    assert routing.primary_healthy(url) and routing.primary_healthy(url) and len(calls) == 2
    assert routing.primary_healthy('https://next.trycloudflare.com/v1') and len(calls) == 3
    assert calls[0] == 'https://demo.trycloudflare.com/health'


@pytest.mark.parametrize(('failure', 'expected'), [
    ('none', ['unicorn-r3']), ('health', ['dahl-model']),
    ('unicorn-r3', ['unicorn-r3', 'dahl-model']),
    ('both', ['unicorn-r3', 'dahl-model', 'space-model']),
])
def test_order_strip_and_trace(monkeypatch, tmp_path, failure, expected):
    calls = []
    remote = SimpleNamespace(update=lambda **kwargs: calls.append(kwargs))
    for key, value in {
        'DEMO_PRIMARY_LLM_URL': 'https://demo.trycloudflare.com', 'LAWVN_UNICORN_KEY': 'stub',
        'DEMO_FALLBACK_LLM_URL': 'https://space.hf.space/v1', 'DEMO_FALLBACK_LLM_MODEL': 'space-model',
        'DEMO_FALLBACK_LLM_KEY_ENV': 'STUB_SPACE_KEY', 'STUB_SPACE_KEY': 'stub',
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(routing, 'primary_healthy', lambda _: failure != 'health')
    monkeypatch.setattr(llm, '_provider_settings', lambda: SimpleNamespace(
        cloud_route=lambda: SimpleNamespace(base_url='https://inference.dahl.global/v1', api_key='stub',
                                            models=['dahl-model'], min_tokens=0, reasoning_effort=''),
        cloud_llm_timeout=45))

    class Chat:
        def __init__(self, model, **kwargs):
            self.model = model
            self.metadata = kwargs.get('metadata') or {}

        def with_config(self, *, metadata):
            return Chat(self.model, metadata=metadata)

        def bind_tools(self, tools):
            assert tools == ['stub tool']
            return self

        def invoke(self, input, config, **kwargs):
            calls.append(self.model)
            if self.model == failure or (failure == 'both' and self.model != 'space-model'):
                req = httpx.Request('POST', 'https://example.invalid')
                raise APIStatusError('stub', response=httpx.Response(503, request=req), body=None)
            return AIMessage(content='<think>không được lộ</think>{"answer":"Trả lời","citations":[]}',
                             response_metadata=self.metadata)

    monkeypatch.setattr(llm, 'DemoChatOpenAI', Chat)
    llm._unicorn_model.cache_clear()
    trace = Trace(TraceStore(tmp_path), 'draft')
    model = llm.chat_model(tool_calling=True).bind_tools(['stub tool'])
    reply = trace.wrap('agent', lambda _: (model.invoke('stub prompt'), {}))({})
    assert parse_reply(reply)[0] == {'answer': 'Trả lời', 'citations': []}
    assert calls == expected and '<think>' not in reply.content
    trace.finish('ok', remote)
    metadata = calls[-1]['metadata']['nodes'][0]
    routes = {'unicorn-r3': 'kaggle_unicorn', 'dahl-model': 'dahl', 'space-model': 'hf_space_1p7b'}
    assert metadata['llm_route'] == reply.response_metadata['llm_route'] == routes[expected[-1]]
    assert metadata['llm_route_reason'] == reply.response_metadata['llm_route_reason']
    if failure == 'both':
        assert 'dahl:503' in metadata['llm_route_reason'] and 'kaggle_unicorn:503' in metadata['llm_route_reason']


@pytest.mark.parametrize('url', ['https://deepseek.com', 'https://api.deepseek.com/v1',
                                  'https://api.deepseek.com./v1', 'http://evil.invalid/v1'])
def test_disallow_direct_even_with_old_override(monkeypatch, url):
    monkeypatch.setenv('DEMO_ALLOW_DEEPSEEK', 'true')
    monkeypatch.setenv('DEMO_PRIMARY_LLM_URL', url)
    monkeypatch.setenv('LAWVN_UNICORN_KEY', 'stub')
    assert routing.primary_endpoint() is None
    with pytest.raises(ValueError):
        routing.safe_base_url(url)
