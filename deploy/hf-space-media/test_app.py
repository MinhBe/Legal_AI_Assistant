import asyncio
import io
import threading

import app as media
import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv('MEDIA_API_KEY', 'stub-key')
    with TestClient(media.app) as test_client:
        yield test_client


AUTH = {'Authorization': 'Bearer stub-key'}


def test_health_and_auth(client):
    assert client.get('/health').json() == {'status': 'ok'}
    assert client.post('/asr', content=b'not multipart').status_code == 401
    assert client.post('/asr', headers=AUTH).status_code == 415


def test_asr_payload_and_size(client, monkeypatch):
    monkeypatch.setattr(media, 'transcribe', lambda data, suffix: (data.decode() + suffix, 1.25))
    assert client.post('/asr', headers=AUTH, files={'file': ('demo.wav', b'hello')}).json() == {
        'text': 'hello.wav', 'duration_seconds': 1.25,
    }
    assert client.post('/asr', headers=AUTH, files={'file': ('demo.exe', b'hello')}).status_code == 415
    monkeypatch.setattr(media, 'ASR_LIMIT', 4)
    assert client.post('/asr', headers=AUTH, files={'file': ('demo.wav', b'12345')}).status_code == 413

    def chunks():
        yield b'x' * 65_536
        yield b'x' * 5

    assert client.post('/asr', headers={**AUTH, 'Content-Type': 'multipart/form-data; boundary=x'},
                       content=chunks()).status_code == 413


def test_decoded_duration_checked_before_model(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(media.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(
        returncode=0, stdout=b'\x00\x00' * (120 * 16000 + 1),
    ))
    with pytest.raises(media.BadMedia) as error:
        media.transcribe(b'audio', '.wav')
    assert error.value.status == 413


def test_ocr_format_and_pages(client, monkeypatch):
    monkeypatch.setattr(media.ocr_engine, '_engine', lambda: lambda image: str(image.size))
    img = Image.new('RGB', (20, 21))
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    assert client.post('/ocr', headers=AUTH, files={'file': ('demo.png', buf.getvalue())}).json() == {
        'text': '(20, 21)', 'pages': 1,
    }
    assert client.post('/ocr', headers=AUTH, files={'file': ('demo.jpg', buf.getvalue())}).status_code == 422
    buf = io.BytesIO()
    img.save(buf, 'PDF', save_all=True, append_images=[img] * 10)
    assert client.post('/ocr', headers=AUTH, files={'file': ('demo.pdf', buf.getvalue())}).status_code == 413
    buf = io.BytesIO()
    img.save(buf, 'PDF')
    assert client.post('/ocr', headers=AUTH, files={'file': ('demo.pdf', buf.getvalue())}).json() == {
        'text': '(42, 44)', 'pages': 1,
    }


def test_only_one_worker_and_one_waiter(monkeypatch):
    monkeypatch.setenv('MEDIA_API_KEY', 'stub-key')
    monkeypatch.setattr(media, 'QUEUE_SECONDS', 0.1)
    started, release = threading.Event(), threading.Event()

    def work(*_):
        started.set()
        assert release.wait(5)
        return 'ok', 1

    monkeypatch.setattr(media, 'transcribe', work)

    async def exercise():
        async with (
            media.app.router.lifespan_context(media.app),
            httpx.AsyncClient(transport=httpx.ASGITransport(app=media.app),
                              base_url='http://test') as client,
        ):
            async def call():
                return await client.post('/asr', headers=AUTH, files={'file': ('demo.wav', b'a')})

            first = asyncio.create_task(call())
            try:
                assert await asyncio.to_thread(started.wait, 2)
                second = asyncio.create_task(call())
                await asyncio.sleep(0)
                assert (await call()).status_code == 429
                assert (await second).status_code == 429
            finally:
                release.set()
                assert (await first).status_code == 200

    asyncio.run(exercise())
