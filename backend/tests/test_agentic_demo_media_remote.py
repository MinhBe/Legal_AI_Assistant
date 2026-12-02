import sys
from types import ModuleType

import httpx
import pytest
from app.agentic_demo import llm_routing, media_remote


@pytest.fixture(autouse=True)
def configure(monkeypatch, tmp_path):
    monkeypatch.setenv('MEDIA_SPACE_URL', 'https://stub.hf.space/')
    monkeypatch.setenv('MEDIA_API_KEY', 'stub-key')
    for name in ('DEMO_PRIMARY_LLM_URL', 'DEMO_PRIMARY_LLM_KEY_ENV', 'NEON_DATABASE_URL'):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(llm_routing, 'ENDPOINT_FILE', tmp_path / 'endpoint.conf')
    return llm_routing.ENDPOINT_FILE


def stub(monkeypatch, handler):
    transport = httpx.MockTransport(handler)
    factory = httpx.Client
    monkeypatch.setattr(media_remote.httpx, 'Client', lambda **kwargs: factory(transport=transport, **kwargs))


@pytest.mark.parametrize(('method', 'route', 'filename', 'metadata'), [
    ('transcribe', '/asr', 'mau.wav', {'duration_seconds': 1.25}),
    ('read_document', '/ocr', 'scan.pdf', {'pages': 2}),
])
def test_success(monkeypatch, method, route, filename, metadata):
    def handle(request):
        assert request.method == 'POST'
        assert str(request.url) == f'https://stub.hf.space{route}'
        assert request.headers['Authorization'] == 'Bearer stub-key'
        assert request.extensions['timeout']['read'] == 90.0
        assert request.headers['Content-Type'].startswith('multipart/form-data;')
        body = request.read()
        assert f'name="file"; filename="{filename}"'.encode() in body and b'\r\nsample\r\n' in body
        return httpx.Response(200, json={'text': 'tiếng Việt', **metadata})

    stub(monkeypatch, handle)
    assert getattr(media_remote, method)(b'sample', filename) == ('tiếng Việt', metadata)


@pytest.mark.parametrize('source', ['local', 'runtime'])
def test_kaggle_uses_shared_endpoint_and_key(monkeypatch, configure, source):
    monkeypatch.delenv('MEDIA_SPACE_URL')
    monkeypatch.setenv('LAWVN_UNICORN_KEY', 'stub-unicorn')
    if source == 'local':
        configure.write_text('DEMO_PRIMARY_LLM_URL=https://first.trycloudflare.com/v1\n', encoding='ascii')

        def rotate():
            configure.write_text('DEMO_PRIMARY_LLM_URL=https://next.trycloudflare.com/v1\n', encoding='ascii')
    else:
        monkeypatch.setenv('NEON_DATABASE_URL', 'stub-no-db-access')
        cloud = ModuleType('app.v55_cloud_llm')
        cloud.unicorn_endpoint = lambda: 'https://first.trycloudflare.com/v1'
        monkeypatch.setitem(sys.modules, cloud.__name__, cloud)

        def rotate():
            cloud.unicorn_endpoint = lambda: 'https://next.trycloudflare.com/v1'

    seen = []

    def handle(request):
        assert request.headers['Authorization'] == 'Bearer stub-unicorn'
        seen.append(str(request.url))
        if request.url.path == '/asr':
            return httpx.Response(200, json={'text': 'tiếng Việt', 'duration_seconds': 1.25})
        return httpx.Response(200, json={'text': 'hợp đồng', 'pages': 1})

    stub(monkeypatch, handle)
    assert media_remote.transcribe(b'sample', 'mau.wav') == ('tiếng Việt', {'duration_seconds': 1.25})
    rotate()
    assert media_remote.read_document(b'sample', 'scan.pdf') == ('hợp đồng', {'pages': 1})
    assert seen == ['https://first.trycloudflare.com/asr', 'https://next.trycloudflare.com/ocr']


@pytest.mark.parametrize(('upstream', 'expected', 'message'), [
    (401, 502, 'khoá'), (413, 413, 'giới hạn'), (429, 429, 'bận'), (503, 503, 'đang ngủ'),
    (200, 502, 'không hợp lệ'),
])
def test_http_errors_sanitized(monkeypatch, upstream, expected, message):
    stub(monkeypatch, lambda _: httpx.Response(upstream, text='upstream-private-detail'))
    with pytest.raises(media_remote.MediaRemoteError, match=message) as error:
        media_remote.transcribe(b'sample', 'mau.wav')
    assert error.value.status_code == expected
    assert 'upstream-private-detail' not in str(error.value)


def test_read_timeout(monkeypatch):
    def handle(request):
        raise httpx.ReadTimeout('upstream-private-detail', request=request)

    stub(monkeypatch, handle)
    with pytest.raises(media_remote.MediaRemoteError, match='90 giây') as error:
        media_remote.read_document(b'sample', 'scan.pdf')
    assert error.value.status_code == 504


def test_no_redirect(monkeypatch):
    seen = []

    def handle(request):
        seen.append(request.url.host)
        return httpx.Response(302, headers={'Location': 'https://other.example/asr'})

    stub(monkeypatch, handle)
    with pytest.raises(media_remote.MediaRemoteError, match='chuyển hướng'):
        media_remote.transcribe(b'sample', 'mau.wav')
    assert seen == ['stub.hf.space']


@pytest.mark.parametrize('url', ['', 'http://stub.hf.space', 'https://stub.hf.space?token=a'])
def test_config_error(monkeypatch, url):
    monkeypatch.setenv('MEDIA_SPACE_URL', url)
    with pytest.raises(media_remote.MediaRemoteError, match='MEDIA_SPACE_URL'):
        media_remote.transcribe(b'sample', 'mau.wav')
