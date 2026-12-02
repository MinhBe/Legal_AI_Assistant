"""Đo HTTP loopback trên Windows/Linux; không in nội dung nhận diện hay khoá."""
import io
import os
import secrets
import subprocess
import sys
import threading
from pathlib import Path
from time import perf_counter, sleep

import httpx
import psutil
import pypdfium2

SPACE = Path(__file__).resolve().parent
ROOT = SPACE.parents[1]
URL = 'http://127.0.0.1:7861'


def sample_image():
    sample = ROOT / 'data/samples/upload/noi-quy-lao-dong.pdf'
    with pypdfium2.PdfDocument(sample) as pdf:
        page = pdf[0]
        bitmap = page.render(scale=150 / 72)
        try:
            buf = io.BytesIO()
            bitmap.to_pil().save(buf, 'PNG')
            return buf.getvalue()
        finally:
            bitmap.close()
            page.close()


def rss_mib(proc):
    total = 0
    for member in [proc, *proc.children(recursive=True)]:
        try:
            total += member.memory_info().rss
        except psutil.NoSuchProcess:
            pass
    return total / 1024**2


def probe(client, proc, route, filename, payload):
    stop = threading.Event()
    peak = [rss_mib(proc)]

    def sample():
        while not stop.wait(0.02):
            peak[0] = max(peak[0], rss_mib(proc))

    sampler = threading.Thread(target=sample)
    sampler.start()
    start = perf_counter()
    try:
        response = client.post(route, files={'file': (filename, payload)})
        elapsed = perf_counter() - start
        rss = rss_mib(proc)
        output = response.json() if response.is_success else {}
        count = len(output.get('text', ''))
        print(f'{route}: HTTP {response.status_code}; {elapsed:.2f} s; '
              f'RSS {rss:.1f} MiB; peak {max(peak[0], rss):.1f} MiB; text {count} chars', flush=True)
        return response.is_success and count > 0
    finally:
        stop.set()
        sampler.join()


def main():
    if not os.environ.get('ASR_MODEL_DIR'):
        raise SystemExit('Cần ASR_MODEL_DIR trỏ tới model CT2 local.')
    image = sample_image()
    audio = (ROOT / 'frontend/public/demo/ghi-am-mau.wav').read_bytes()
    key = secrets.token_urlsafe(32)
    env = {**os.environ, 'MEDIA_API_KEY': key, 'OMP_NUM_THREADS': '2', 'OPENBLAS_NUM_THREADS': '2'}
    start = perf_counter()
    server = subprocess.Popen(
        [sys.executable, '-m', 'uvicorn', 'app:app', '--host', '127.0.0.1', '--port', '7861',
         '--workers', '1', '--no-access-log'], cwd=SPACE, env=env,
    )
    try:
        proc = psutil.Process(server.pid)
        with httpx.Client(base_url=URL, timeout=180, trust_env=False,
                          headers={'Authorization': f'Bearer {key}'}) as client:
            while True:
                if server.poll() is not None or perf_counter() - start > 15:
                    raise SystemExit('Server không khởi động được trên cổng 7861.')
                try:
                    if client.get('/health', timeout=0.3).status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                sleep(0.1)
            print(f'/health: {perf_counter() - start:.2f} s; RSS {rss_mib(proc):.1f} MiB', flush=True)
            results = []
            for _ in range(2):  # cold rồi warm của từng engine trong cùng tiến trình
                results.append(probe(client, proc, '/asr', 'ghi-am-mau.wav', audio))
                results.append(probe(client, proc, '/ocr', 'noi-quy-trang-1.png', image))
            return 0 if all(results) else 1
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == '__main__':
    sys.exit(main())
