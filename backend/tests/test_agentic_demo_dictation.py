"""Demo gắn package sau kiểm tra quyền; chỉ trace bản đã che."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from lawvn_voice import engine
from starlette.testclient import WebSocketDenialResponse

from tests.test_agentic_demo_voice import wav

TEXT = 'Số là không chín một hai ba bốn năm sáu bảy tám. jane@example.com'


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setenv('AGENTIC_DEMO_LOCAL', '1')
    monkeypatch.setenv('DEMO_MODE', 'true')
    from app.agentic_demo import server

    with TestClient(server.app, base_url='http://localhost', client=('127.0.0.1', 1234)) as client:
        yield client


@pytest.fixture
def traces(local, monkeypatch, tmp_path):
    from app.agentic_demo import api, asr_trace
    from app.agentic_demo.tracing import TraceStore

    store, events = TraceStore(tmp_path), []
    monkeypatch.setattr(asr_trace, 'traces', lambda: store)
    monkeypatch.setattr(asr_trace, 'demo_client', lambda: SimpleNamespace(trace=lambda **kw: events.append(kw)))
    monkeypatch.setitem(local.app.dependency_overrides, api.get_graphs,
                        lambda: pytest.fail('dictation loaded graph'))
    return store, events


def check_trace(traces, role, kind):
    store, events = traces
    [row] = store.list(1)
    [event] = events
    assert row['kind'] == 'asr'
    assert event['tags'] == ['variant=voice'] and event['user_id'] == role
    assert event['metadata']['utterance_kind'] == kind
    assert '[SỐ_' in event['metadata']['transcript_masked']
    assert 'jane@example.com' not in str(events)
    assert 'không chín' not in str(store.get(row['trace_id']))


@pytest.mark.parametrize('role', ['user', 'lawyer', 'admin'])
def test_post_asr_no_graph(local, traces, monkeypatch, role):
    monkeypatch.setattr(engine, 'transcribe_file', lambda data, mime: (
        TEXT, {'model': 'stub', 'language': 'vi', 'duration_s': 1, 'mime': mime, 'asr_quality': {}},
    ))
    response = local.post('/api/demo/asr', headers={'X-Demo-Role': role},
                          files={'file': ('x.wav', wav(), 'audio/wav')})
    assert response.status_code == 200, response.text
    assert response.json()['text'] == TEXT
    check_trace(traces, role, 'file')


def test_stream_no_graph(local, traces, monkeypatch):
    monkeypatch.setattr(engine, 'transcribe_pcm', lambda pcm, beam: TEXT)
    with local.websocket_connect('ws://localhost/api/demo/asr/stream?role=lawyer',
                                 headers={'Origin': 'http://localhost'}) as ws:
        ws.send_bytes(b'\0\x10' * 320)
        ws.send_json({'type': 'stop'})
        assert ws.receive_json() == {'type': 'final', 'text': TEXT}
        assert ws.receive()['code'] == 1000
    check_trace(traces, 'lawyer', 'final')


def test_stream_rejects_cross_origin(local):
    with pytest.raises(WebSocketDenialResponse) as denied, local.websocket_connect(
        'ws://localhost/api/demo/asr/stream', headers={'Origin': 'http://elsewhere.invalid'},
    ):
        pytest.fail('cross-origin connection accepted')
    assert denied.value.status_code == 403


def test_voice_page_uses_package(monkeypatch, local):
    monkeypatch.setenv('DEMO_VARIANT', 'voice')
    page = local.get('/').text
    assert 'src="/api/demo/lawvn-voice.js"' in page and 'window.attachVoice' in page
    assert '<select' not in page
    assert "url += `/${kind}`" in page and "ask(audio ? 'audio' : 'file'" in page
    assert local.get('/api/demo/lawvn-voice-worklet.js').headers['content-type'].startswith('text/javascript')
