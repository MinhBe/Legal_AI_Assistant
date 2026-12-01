"""Kiểm tra nhập liệu và quyền riêng tư mà không tải model."""
import io
import sys
import wave
from hashlib import sha256
from types import SimpleNamespace

import pytest
from app.agentic_demo import api, ingest
from app.agentic_demo.lang import detect_language
from app.agentic_demo.media import DOCX, AudioInputError
from app.agentic_demo.ocr import read_document
from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from tests.test_agentic_demo_graph import QUESTION, demo  # noqa: F401


def wav(seconds=1):
    data = io.BytesIO()
    with wave.open(data, 'wb') as target:
        target.setparams((1, 2, 16000, 0, 'NONE', ''))
        target.writeframes(b'\0\0' * 16000 * seconds)
    return data.getvalue()


@pytest.fixture
def client(demo, monkeypatch):  # noqa: F811
    graphs, _ = demo
    monkeypatch.setenv('DEMO_MODE', 'true')
    app = FastAPI()
    app.include_router(api.router)
    app.dependency_overrides[api.get_graphs] = lambda: graphs
    app.dependency_overrides[api.chat_user] = lambda: {'role': 'user', 'username': 'test'}
    return TestClient(app)


def test_detect_language():
    assert detect_language('How long can my probation period last under Vietnamese labour law?') == 'en'
    assert detect_language(QUESTION) == 'vi'
    assert detect_language('123') == 'vi'


def test_routes_and_privacy(client, demo, monkeypatch):  # noqa: F811
    graphs, calls = demo
    monkeypatch.setattr(ingest, 'transcribe', lambda *_: (
        'Thời gian thử việc? Số là không chín một hai ba bốn năm sáu bảy tám.',
        {'language': 'vi', 'model': 'stub', 'duration_s': 1},
    ))
    monkeypatch.setattr(ingest, 'read_document', lambda *_: (QUESTION, {'ocr_pages': 1, 'model': 'stub'}))
    image = io.BytesIO()
    Image.new('RGB', (20, 20)).save(image, 'PNG')
    for kind, payload in [('text', None), ('audio', ('fake.txt', wav(), 'audio/wav')),
                          ('file', ('fake.txt', image.getvalue(), 'image/png'))]:
        url = '/api/demo/chat' + ('/' + kind if payload else '')
        response = client.post(url, files={'file': payload}) if payload else client.post(url, json={'question': QUESTION})
        assert response.status_code == 200, response.json()
        row = response.json()
        assert row['source']['type'] == kind and row['language'] == 'vi'
        trace = graphs.traces.get(row['trace_id'])
        assert 'không chín' not in str(trace) + str(calls)
        assert {'ingest', 'guard', 'detect_lang'} <= {span['node'] for span in trace['spans']}
        if kind == 'audio':
            assert row['guard']['action'] == 'mask'
            assert 'asr' in [s['node'] for s in trace['spans']]
            key = sha256(f"user:test\0{row['thread_id']}".encode()).hexdigest()
            state = graphs.chat_graph.get_state({'configurable': {'thread_id': key}}).values
            assert state['source']['type'] == 'audio'
            assert 'không chín' not in str(state) and 'payload' not in state


@pytest.mark.parametrize('kind,mime,limit', [('audio', 'audio/wav', 15), ('file', 'application/pdf', 10)])
def test_limits_and_fake_mime(client, kind, mime, limit):
    url = '/api/demo/chat/' + kind
    assert client.post(url, files={'file': ('x', b'x', mime)}).status_code == 415
    assert client.post(url, files={'file': ('x', b'x' * (limit * 1024 * 1024 + 1), mime)}).status_code == 413


def test_audio_limit_and_cleanup(tmp_path, monkeypatch):
    from tempfile import TemporaryDirectory

    from app.agentic_demo import speech

    monkeypatch.setattr(speech, 'TemporaryDirectory', lambda **kw: TemporaryDirectory(dir=tmp_path, **kw))
    with pytest.raises(AudioInputError, match='120'):
        speech.transcribe(wav(121), 'audio/wav')
    assert not list(tmp_path.iterdir())


def test_mime_mismatch_for_valid_image(client):
    out = io.BytesIO()
    Image.new('RGB', (10, 10)).save(out, 'PNG')
    assert client.post('/api/demo/chat/file', files={'file': ('x.pdf', out.getvalue(), 'application/pdf')}).status_code == 415


def test_docx_and_text_layer_skip_ocr(monkeypatch):
    def fail(_):
        pytest.fail('Không OCR khi đã có lớp văn bản.')

    monkeypatch.setattr('app.agentic_demo.ocr._image', fail)
    doc = Document()
    doc.add_paragraph(QUESTION)
    out = io.BytesIO()
    doc.save(out)
    text, info = read_document(out.getvalue(), DOCX)
    assert text == QUESTION and info['ocr_pages'] == 0

    class TextPdf:
        def __init__(self, _):
            pass

        def __len__(self):
            return 1

        def __getitem__(self, _):
            return SimpleNamespace(get_textpage=lambda: SimpleNamespace(get_text_range=lambda: 'Việc làm'))

        def close(self):
            pass

    monkeypatch.setitem(sys.modules, 'pypdfium2', SimpleNamespace(PdfDocument=TextPdf, PdfiumError=RuntimeError))
    text, info = read_document(b'%PDF-1.7\n%%EOF', 'application/pdf')
    assert text == 'Việc làm' and info['ocr_pages'] == 0


def test_prompt_and_citations(demo):  # noqa: F811
    graphs, calls = demo
    answer = graphs.chat('How long can my probation period last under Vietnamese labour law?')
    assert answer['language'] == 'en'
    assert 'English' in calls[-1][0].content
    assert answer['citations'][0]['provision_ref'] == 'Điều 25'
