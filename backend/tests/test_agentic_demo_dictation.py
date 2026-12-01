"""Dictation contract: no downloads, graph or real ASR."""
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.agentic_demo import speech
from fastapi.testclient import TestClient
from tests.test_agentic_demo_voice import wav


@pytest.fixture
def local(monkeypatch):
    monkeypatch.setenv('AGENTIC_DEMO_LOCAL', '1')
    monkeypatch.setenv('DEMO_MODE', 'true')
    from app.agentic_demo import server

    return TestClient(server.app, base_url='http://localhost', client=('127.0.0.1', 1234))


def test_model_selection_and_idle(monkeypatch):
    loaded, timers, calls = [], [], []

    class Timer:
        def __init__(self, delay, call):
            assert delay == 600
            self.call = call
            timers.append(self)

        def start(self):
            assert self.daemon

        def cancel(self):
            pass

    def load(name):
        loaded.append(name)
        return SimpleNamespace(
            detect_language=lambda **_: ('fr', 0.9, []),
            transcribe=lambda _, **kw: (calls.append(kw) or iter(()), SimpleNamespace(
                language=kw['language'], language_probability=1.0)),
        )

    monkeypatch.setattr(speech, '_MODELS', {})
    monkeypatch.setattr(speech, 'Timer', Timer)
    monkeypatch.setattr(speech, '_load_model', load)
    monkeypatch.setenv('DEMO_ASR_MODEL_VI', 'phowhisper-stub')
    monkeypatch.setenv('DEMO_ASR_MODEL_OTHER', 'small')
    for lang in ('auto', 'en', 'auto'):
        speech.transcribe(wav(), 'audio/wav', lang)
    assert loaded == ['phowhisper-stub', 'small']
    assert [call['language'] for call in calls] == ['vi', 'en', 'fr']
    timers[1].call()  # Stale timer for small must not evict the recently reused instance.
    assert set(speech._MODELS) == {'phowhisper-stub', 'small'}
    timers[-1].call()
    speech.transcribe(wav(), 'audio/wav', 'auto')
    assert calls[-1]['language'] == 'vi' and len(loaded) == 2


@pytest.mark.parametrize('role', ['user', 'lawyer', 'admin'])
def test_post_asr_no_graph(local, monkeypatch, tmp_path, role):
    from app.agentic_demo import api, dictation
    from app.agentic_demo.tracing import TraceStore

    store, events = TraceStore(tmp_path), []
    monkeypatch.setattr(dictation, 'traces', lambda: store)
    monkeypatch.setattr(dictation, 'demo_client', lambda: SimpleNamespace(trace=lambda **kw: (
        events.append(kw) or SimpleNamespace())))
    monkeypatch.setitem(local.app.dependency_overrides, api.get_graphs, lambda: pytest.fail('dictation loaded graph'))
    monkeypatch.setattr(speech, 'transcribe', lambda data, mime, lang: (
        'Số là không chín một hai ba bốn năm sáu bảy tám. jane@example.com',
        {'model': 'stub', 'language': lang, 'duration_s': 1, 'mime': mime, 'asr_quality': {}},
    ))
    response = local.post('/api/demo/asr?lang=en', headers={'X-Demo-Role': role},
                          files={'file': ('x.wav', wav(), 'audio/wav')})
    assert response.status_code == 200, response.text
    row = response.json()
    assert set(row) == {'text', 'language', 'model', 'duration_s', 'elapsed_ms'} and row['language'] == 'en'
    [trace_row] = store.list(1)
    assert trace_row['kind'] == 'asr'
    assert events[0]['tags'] == ['variant=voice'] and events[0]['user_id'] == role
    # Ô nhập nhận nguyên văn; trace chỉ có bản đã che.
    assert 'jane@example.com' in row['text'] and '[SỐ_' in events[-1]['metadata']['transcript_masked']
    assert 'jane@example.com' not in str(events)
    assert 'không chín' not in str(store.get(trace_row['trace_id']))


def test_stream_frames_stop_and_busy(local, monkeypatch):
    decoded = []

    def stub(pcm, lang, *, beam_size):
        decoded.append((len(pcm), lang, beam_size))
        return 'Thử việc. jane@example.com'

    monkeypatch.setattr('app.agentic_demo.dictation.decode_pcm', stub)
    origin = {'Origin': 'http://localhost'}
    with local.websocket_connect('ws://localhost/api/demo/asr/stream?role=lawyer&lang=en', headers=origin) as ws:
        with local.websocket_connect('ws://localhost/api/demo/asr/stream?role=admin', headers=origin) as busy:
            assert busy.receive_json()['code'] == 'busy'
        speech_frame = b'\x00\x10' * 1600
        for _ in range(15):
            ws.send_bytes(speech_frame)
        partial = ws.receive_json()
        assert partial == {'type': 'partial', 'text': 'Thử việc. jane@example.com'}
        for _ in range(8):
            ws.send_bytes(b'\0\0' * 1600)
        assert ws.receive_json() == {'type': 'final', 'text': partial['text']}
        ws.send_bytes(speech_frame)
        ws.send_json({'type': 'stop'})
        assert ws.receive_json() == {'type': 'final', 'text': partial['text']}
        assert ws.receive()['code'] == 1000
    assert decoded == [(48000, 'en', 1), (48000, 'en', 2), (3200, 'en', 2)]


def test_stream_rejects_cross_origin(local):
    from starlette.testclient import WebSocketDenialResponse

    with pytest.raises(WebSocketDenialResponse) as denied, local.websocket_connect(
        'ws://localhost/api/demo/asr/stream?role=admin', headers={'Origin': 'http://elsewhere.invalid'},
    ):
        pytest.fail('cross-origin connection accepted')
    assert denied.value.status_code == 403


def test_stream_limit_and_invalid_frame(local, monkeypatch):
    from app.agentic_demo import dictation

    monkeypatch.setattr(dictation, 'SESSION_SECONDS', 1)
    monkeypatch.setattr(dictation, 'decode_pcm', lambda pcm, *a, **k: str(len(pcm)))
    url = 'ws://localhost/api/demo/asr/stream?role=admin'
    with local.websocket_connect(url) as ws:
        ws.send_bytes(b'bad')
        assert ws.receive_json() == {'type': 'error', 'code': 'invalid_frame'}
        assert ws.receive()['code'] == 1003
    with local.websocket_connect(url) as ws:
        for _ in range(5):
            ws.send_bytes(b'\x00\x10' * 3200)
        assert ws.receive_json() == {'type': 'final', 'text': '32000'}
        assert ws.receive()['code'] == 1000


def test_voice_worklet_and_page(monkeypatch, local):
    monkeypatch.setenv('DEMO_VARIANT', 'voice')
    assert local.get('/voice-worklet.js').headers['content-type'].startswith('text/javascript')
    node = shutil.which('node')
    if not node:
        pytest.skip('Node is required for the UI stub')
    directory = Path(__file__).resolve().parent
    subprocess.run([node, str(directory / 'agentic_demo_dictation_ui.cjs'),
                    str(directory.parent / 'app' / 'agentic_demo' / 'static')], check=True, timeout=10)
