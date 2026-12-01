import io
import sys
import wave
from types import SimpleNamespace

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from starlette.requests import HTTPConnection
from starlette.testclient import WebSocketDenialResponse

from lawvn_voice import create_router, engine, router


def wav(seconds=1):
    out = io.BytesIO()
    with wave.open(out, 'wb') as file:
        file.setparams((1, 2, 16000, 0, 'NONE', ''))
        file.writeframes(b'\0\x10' * (seconds * 16000))
    return out.getvalue()


@pytest.fixture
def demo(monkeypatch):
    calls, events, timers, loads = [], [], [], []

    class Timer:
        def __init__(self, delay, callback):
            assert delay == 600
            self.expire = callback
            timers.append(self)

        def start(self):
            assert self.daemon

        def cancel(self):
            pass

    class Model:
        def transcribe(self, audio, *, language, vad_filter, beam_size):
            assert language == 'vi' and vad_filter
            calls.append((len(audio), beam_size))
            segment = SimpleNamespace(text=' Chào, đây là lời nói. ', avg_logprob=-0.2, no_speech_prob=0.1)
            return iter((segment,)), SimpleNamespace(language='vi', language_probability=1)

    def load(name):
        loads.append(name)
        return Model()

    async def hook(kind, text, info):
        events.append((kind, text, info.copy()))
        info['language'] = 'changed by hook'

    def require(conn: HTTPConnection):
        if conn.headers.get('x-test') != 'allowed':
            raise HTTPException(403)

    monkeypatch.setenv('LAWVN_VOICE_MODEL', 'phowhisper-fake')
    monkeypatch.setattr(engine, '_MODELS', {})
    monkeypatch.setattr(engine, '_load_model', load)
    monkeypatch.setattr(engine, 'Timer', Timer)
    app = FastAPI()
    app.include_router(create_router(dependencies=[Depends(require)], on_transcript=hook), prefix='/voice')
    with TestClient(app, headers={'x-test': 'allowed'}) as client:
        yield SimpleNamespace(client=client, calls=calls, events=events, timers=timers, loads=loads)


POST = '/voice/asr'
WS = POST + '/stream'
TEXT = 'Chào, đây là lời nói.'
AUDIO = b'\0\x10' * 1600


def upload(client, data=None, mime='audio/wav', url=POST):
    return client.post(url, files={'file': ('test.wav', wav() if data is None else data, mime)})


def test_whisper_constructor_is_cpu_int8_and_offline(monkeypatch):
    def model(name, **kwargs):
        assert name == engine.DEFAULT_MODEL
        assert kwargs == dict(device='cpu', compute_type='int8', cpu_threads=4,
                              num_workers=1, local_files_only=True)
        return 'fake'

    monkeypatch.setitem(sys.modules, 'faster_whisper', SimpleNamespace(WhisperModel=model))
    assert engine._load_model(engine.DEFAULT_MODEL) == 'fake'


def test_upload_laziness_idle_and_hook(demo):
    assert demo.loads == []
    response = upload(demo.client, url=POST + '?lang=en')
    assert response.status_code == 200
    assert response.json() | {'elapsed_ms': 0} == dict(text=TEXT, language='vi', model='phowhisper-fake',
                                                       duration_s=1, elapsed_ms=0)
    assert demo.calls == [(16000, 2)]
    assert demo.events[0][:2] == ('file', TEXT)
    assert engine.transcribe_pcm(AUDIO, 1) == TEXT
    demo.timers[0].expire()
    assert demo.loads == ['phowhisper-fake']
    demo.timers[1].expire()
    assert engine.transcribe_pcm(AUDIO, 2) == TEXT
    assert demo.loads == ['phowhisper-fake'] * 2


def test_upload_limits_and_bad_media(demo):
    assert upload(demo.client, wav(), 'audio/mpeg').status_code == 415
    assert upload(demo.client, b'RIFF\x00\x00\x00\x00WAVE').status_code == 422
    assert upload(demo.client, b'a' * (15 * 1024 * 1024 + 1)).status_code == 413
    assert upload(demo.client, b'a' * (16 * 1024 * 1024)).status_code == 413
    too_long = upload(demo.client, wav(121))
    assert too_long.status_code == 422 and '120' in too_long.json()['detail']
    assert demo.loads == [] and demo.events == []


def test_ws_partial_final_stop_and_busy(demo):
    with demo.client.websocket_connect(WS) as ws:
        with demo.client.websocket_connect(WS) as busy:
            assert busy.receive_json() == {'type': 'error', 'code': 'busy'}
            assert busy.receive()['code'] == 1013
        assert upload(demo.client).status_code == 409
        for _ in range(15):
            ws.send_bytes(AUDIO)
        assert ws.receive_json() == {'type': 'partial', 'text': TEXT}
        for _ in range(8):
            ws.send_bytes(bytes(len(AUDIO)))
        assert ws.receive_json() == {'type': 'final', 'text': TEXT}
        ws.send_bytes(AUDIO)
        ws.send_json({'type': 'stop'})
        assert ws.receive_json() == {'type': 'final', 'text': TEXT}
        assert ws.receive()['code'] == 1000
    assert demo.calls == [(24000, 1), (24000, 2), (1600, 2)]
    assert [event[0] for event in demo.events] == ['partial', 'final', 'final']
    assert upload(demo.client).status_code == 200


def test_ws_limits_and_bad_frame(demo, monkeypatch):
    monkeypatch.setattr(router, 'SESSION_SECONDS', 1)
    with demo.client.websocket_connect(WS) as ws:
        ws.send_bytes(b'bad')
        assert ws.receive_json() == {'type': 'error', 'code': 'invalid_frame'}
        assert ws.receive()['code'] == 1003
    with demo.client.websocket_connect(WS) as ws:
        for _ in range(5):
            ws.send_bytes(AUDIO * 2)
        assert ws.receive_json() == {'type': 'final', 'text': TEXT}
        assert ws.receive()['code'] == 1000
    assert demo.calls == [(16000, 2)]
    with demo.client.websocket_connect(WS) as ws:
        assert ws.receive_json() == {'type': 'final', 'text': ''}
        assert ws.receive()['code'] == 1000


def test_dependencies_and_assets(demo):
    headers = {'x-test': 'denied'}
    assert demo.client.post(POST, headers=headers).status_code == 403
    with pytest.raises(WebSocketDenialResponse) as denied, demo.client.websocket_connect(WS, headers=headers):
        pytest.fail('WS requires dependency')
    assert denied.value.status_code == 403
    for name in ('lawvn-voice.js', 'lawvn-voice-worklet.js'):
        response = demo.client.get('/voice/' + name, headers=headers)
        assert response.status_code == 200 and response.headers['content-type'].startswith('text/javascript')
