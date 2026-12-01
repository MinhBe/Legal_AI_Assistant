"""Replay 16 kHz mono PCM WAV through the actual ASGI WS route, without opening a port."""
import argparse
import json
import os
import sys
import wave
from pathlib import Path
from threading import Thread
from time import perf_counter, sleep

from bench_asr import BACKEND, RAM_START_LIMIT, guarded_worker, ram_percent


def replay(path, lang):
    sys.path.insert(0, str(BACKEND))
    os.environ.update(AGENTIC_DEMO_LOCAL='1', DEMO_MODE='true', DEMO_LANGFUSE_LOCAL='false')
    from app.agentic_demo.server import app
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect

    with wave.open(str(path), 'rb') as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (16000, 1, 2):
            raise ValueError('Expected mono PCM16 16 kHz WAV')
        frames = wav.readframes(118 * 16000)
    ram = ram_percent()
    if ram is None or ram >= RAM_START_LIMIT:
        return {'status': 'ram_unavailable' if ram is None else 'ram_limit', 'ram_percent': ram}
    client = TestClient(app, client=('127.0.0.1', 1234))
    partial_delays, errors = [], []
    final_count = 0
    with client.websocket_connect(f'ws://localhost/api/demo/asr/stream?lang={lang}') as ws:
        start = perf_counter()

        def receive():
            nonlocal final_count
            try:
                while True:
                    msg = ws.receive_json()
                    if msg['type'] == 'partial':
                        partial_delays.append(round((perf_counter() - start) * 1000, 1))
                    elif msg['type'] == 'final':
                        final_count += 1
                    elif msg['type'] == 'error':
                        errors.append(msg['code'])
            except WebSocketDisconnect as exc:
                if exc.code != 1000:
                    errors.append(f'close_{exc.code}')

        reader = Thread(target=receive, daemon=True)
        reader.start()
        for index, offset in enumerate(range(0, len(frames), 640)):
            if not reader.is_alive():
                break
            sleep(max(0, start + (index + 1) * 0.02 - perf_counter()))
            ws.send_bytes(frames[offset:offset + 640].ljust(640, b'\0'))
        if reader.is_alive():
            ws.send_json({'type': 'stop'})
        reader.join()
    return {'status': 'ok' if partial_delays and not errors else 'partial', 'errors': errors,
            'partial_ms_since_audio_start': partial_delays, 'final_count': final_count}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wav', type=Path)
    parser.add_argument('--lang', choices=('vi', 'en', 'auto'), default='vi')
    parser.add_argument('--worker', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        result = replay(args.wav, args.lang)
    else:
        result = guarded_worker(Path(__file__), ['--worker', str(args.wav), '--lang', args.lang])
    print(json.dumps(result))
    return int(result['status'] != 'ok' and not args.worker)


if __name__ == '__main__':
    raise SystemExit(main())
