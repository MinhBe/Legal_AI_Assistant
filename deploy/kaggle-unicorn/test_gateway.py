import asyncio
import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'hf-space-media'))
import gateway
import notebook_support as nb

AUTH = {'Authorization': 'Bearer stub-key'}


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv('MEDIA_API_KEY', 'stub-key')


def test_auth_precedes_work_and_combined_health(monkeypatch):
    calls = []

    def upstream(request):
        calls.append(request)
        assert request.url == 'http://127.0.0.1:8001/health'
        assert request.headers['authorization'] == AUTH['Authorization']
        return httpx.Response(200, json={'status': 'ok'})

    monkeypatch.setattr(gateway.media, 'transcribe', lambda data, suffix: ('tiếng Việt', 1.0))
    monkeypatch.setattr(gateway.media.ocr_engine, 'read_document', lambda data, suffix: ('hợp đồng', 1))
    with TestClient(gateway.create_app(httpx.MockTransport(upstream))) as client:
        for method, route in [('GET', '/health'), ('POST', '/asr'), ('POST', '/ocr'),
                              ('POST', '/v1/chat/completions')]:
            assert client.request(method, route).status_code == 401
            assert client.request(method, route, headers={'Authorization': 'Bearer not-the-key'}).status_code == 401
        assert calls == []
        assert client.get('/health', headers=AUTH).json() == {
            'status': 'degraded', 'llm': 'ok', 'asr': 'pending', 'ocr': 'pending',
        }
        assert client.post('/asr', headers=AUTH, files={'file': ('test.wav', b'fake')}).json() == {
            'text': 'tiếng Việt', 'duration_seconds': 1.0,
        }
        assert client.post('/ocr', headers=AUTH, files={'file': ('test.png', b'fake')}).json() == {
            'text': 'hợp đồng', 'pages': 1,
        }
        assert client.get('/health', headers=AUTH).json() == {
            'status': 'ok', 'llm': 'ok', 'asr': 'ok', 'ocr': 'ok',
        }


def test_proxy_preserves_status_payload_query_and_no_redirect():
    def upstream(request):
        assert request.url == 'http://127.0.0.1:8001/v1/chat/completions?a=1&a=2'
        assert request.headers['authorization'] == AUTH['Authorization']
        assert 'cookie' not in request.headers
        assert json.loads(request.content) == {'stream': False}
        return httpx.Response(429, json={'error': 'busy'}, headers={'retry-after': '2', 'Set-Cookie': 'ignore'})

    with TestClient(gateway.create_app(httpx.MockTransport(upstream))) as client:
        response = client.post('/v1/chat/completions?a=1&a=2', headers={**AUTH, 'Cookie': 'ignore'},
                               json={'stream': False})
        assert response.status_code == 429 and response.json() == {'error': 'busy'}
        assert response.headers['retry-after'] == '2' and 'set-cookie' not in response.headers
        assert client.get('/v1/%2e%2e/health', headers=AUTH).status_code == 400


def test_sse_is_forwarded_incrementally_and_closed():
    async def exercise():
        sent, closed = [], []

        class Chunks(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield b'data: first\n\n'
                assert b'data: first\n\n' in sent
                yield b'data: [DONE]\n\n'

            async def aclose(self):
                closed.append(True)

        async def upstream(request):
            assert await request.aread() == b'{"stream":true}'
            return httpx.Response(200, stream=Chunks(), headers={'content-type': 'text/event-stream'})

        async def send(message):
            if message['type'] == 'http.response.start':
                assert (b'content-type', b'text/event-stream') in message['headers']
            else:
                sent.append(message.get('body'))

        async def receive():
            return {'type': 'http.request', 'body': b'{"stream":true}'}

        app = gateway.create_app(httpx.MockTransport(upstream))
        async with app.router.lifespan_context(app):
            await app({'type': 'http', 'asgi': {'spec_version': '2.4'}, 'method': 'POST',
                       'path': '/v1/chat/completions', 'query_string': b'',
                       'headers': [(b'authorization', b'Bearer stub-key')]}, receive, send)
        assert sent == [b'data: first\n\n', b'data: [DONE]\n\n', b'']
        assert closed

    asyncio.run(exercise())


def test_asr_cuda_selection(monkeypatch):
    def model(name, **kwargs):
        assert name == 'test/public-model'
        assert (kwargs['device'], kwargs['compute_type']) == ('cuda', 'int8_float16')
        return object()

    monkeypatch.delenv('ASR_MODEL_DIR', raising=False)
    monkeypatch.setenv('ASR_MODEL_REPO', 'test/public-model')
    monkeypatch.setenv('ASR_DEVICE', 'cuda')
    monkeypatch.setitem(sys.modules, 'faster_whisper', SimpleNamespace(WhisperModel=model))
    assert gateway.media._asr_engine.__wrapped__() is not None


@pytest.mark.parametrize('cuda_works', [True, False])
def test_ocr_provider_falls_back_as_a_pair(monkeypatch, tmp_path, cuda_works):
    cpu, cuda = 'CPUExecutionProvider', 'CUDAExecutionProvider'
    selected = []
    vocab = tmp_path / 'vocab.json'
    vocab.write_text('[]')

    def session(path, _, providers):
        selected.append(providers[0])
        if cuda in providers and not cuda_works and path.endswith('decoder.onnx'):
            return SimpleNamespace(get_providers=lambda: [cpu])
        return SimpleNamespace(get_providers=lambda: providers)

    monkeypatch.setenv('OCR_DEVICE', 'cuda')
    monkeypatch.setitem(sys.modules, 'cv2', SimpleNamespace(setNumThreads=lambda _: None))
    monkeypatch.setitem(sys.modules, 'huggingface_hub', SimpleNamespace(
        hf_hub_download=lambda _, name, **kw: str(vocab) if name == vocab.name else name,
    ))
    monkeypatch.setitem(sys.modules, 'rapidocr_onnxruntime', SimpleNamespace(RapidOCR=lambda **kw: None))
    monkeypatch.setitem(sys.modules, 'onnxruntime', SimpleNamespace(
        SessionOptions=SimpleNamespace, get_available_providers=lambda: [cuda, cpu],
        preload_dlls=lambda **kw: None, InferenceSession=session,
    ))
    engine = gateway.media.ocr_engine._engine.__wrapped__()
    assert selected == ([cuda, cuda] if cuda_works else [cuda, cuda, cpu, cpu])
    assert engine.encoder.get_providers()[0] == engine.decoder.get_providers()[0] == (cuda if cuda_works else cpu)


def test_reuse_requires_matching_build_digests_and_version(tmp_path, monkeypatch):
    bundle, target = tmp_path / 'source', tmp_path / 'copy'
    bundle.mkdir()
    binary = bundle / 'llama-server'
    binary.write_bytes(b'stub executable')
    identity = {'revision': 'fixed', 'flags': nb.LLAMA_FLAGS, 'cuda': 'stub toolkit'}
    manifest = {'build': identity, 'version': 'stub version',
                'files': {binary.name: hashlib.sha256(binary.read_bytes()).hexdigest()}}
    (bundle / 'manifest.json').write_text(json.dumps(manifest))
    monkeypatch.setattr(nb, '_version', lambda _: 'other version')
    assert not nb._valid_bundle(bundle, target, identity)
    assert not target.exists()
    monkeypatch.setattr(nb, '_version', lambda _: 'stub version')
    assert not nb._valid_bundle(bundle, target, dict(identity, revision='old'))
    assert nb._valid_bundle(bundle, target, identity)
    assert (target / binary.name).read_bytes() == binary.read_bytes()
    binary.write_bytes(b'bad')
    assert not nb._valid_bundle(bundle, tmp_path / 'second-copy', identity)
