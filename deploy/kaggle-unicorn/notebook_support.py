"""Kaggle build reuse and the pre-tunnel smoke benchmark (embedded in the notebook)."""
import glob
import hashlib
import io
import json
import math
import os
import shutil
import struct
import subprocess as sp
import threading
import time
import wave
from pathlib import Path

LLAMA_FLAGS = ['-DGGML_CUDA=ON', '-DGGML_CUDA_NO_VMM=ON', '-DCMAKE_CUDA_ARCHITECTURES=75',
               '-DCMAKE_BUILD_TYPE=Release', '-DLLAMA_BUILD_TESTS=OFF', '-DLLAMA_BUILD_EXAMPLES=OFF']


def bundle_env(bundle):
    inherited = os.environ.get('LD_LIBRARY_PATH', '')
    return dict(os.environ, LD_LIBRARY_PATH=str(bundle) + (':' + inherited if inherited else ''))


def _version(bundle):
    return sp.check_output([str(bundle / 'llama-server'), '--version'], env=bundle_env(bundle),
                           stderr=sp.STDOUT, timeout=20, text=True).strip()


def _digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _valid_bundle(candidate, target, identity):
    try:
        manifest = json.loads((candidate / 'manifest.json').read_text())
        if manifest['build'] != identity or not manifest['version']:
            return False
        files = manifest['files']
        if 'llama-server' not in files or not all(
            (name == 'llama-server' or (name.startswith('lib') and '.so' in name))
            and name == Path(name).name and not (candidate / name).is_symlink()
            for name in files
        ):
            return False
        if not all(_digest(candidate / name) == digest for name, digest in files.items()):
            return False
        shutil.copytree(candidate, target, ignore=lambda _, names: set(names) - set(files) - {'manifest.json'})
        (target / 'llama-server').chmod(0o700)
        if _version(target) == manifest['version']:
            return True
    except (OSError, KeyError, TypeError, ValueError, sp.SubprocessError):
        pass
    shutil.rmtree(target, ignore_errors=True)
    return False


def provision_llama(root, revision, download, inputs=Path('/kaggle/input'), output=Path('/kaggle/working')):
    identity = {'revision': revision, 'flags': LLAMA_FLAGS, 'cuda': sp.check_output(['nvcc', '--version'], text=True)}
    target = root / 'llama-bin'
    shutil.rmtree(target, ignore_errors=True)
    for manifest in sorted(inputs.rglob('llama-bin/manifest.json')):
        if _valid_bundle(manifest.parent, target, identity):
            print(f'LAWVN_LLAMA_BUILD reused revision={revision}', flush=True)
            break
    else:
        source = root / ('llama.cpp-' + revision)
        build = root / 'build'
        if not source.exists():
            archive = root / 'llama.tar.gz'
            download('https://codeload.github.com/ggml-org/llama.cpp/tar.gz/' + revision, archive)
            sp.run(['tar', '-xzf', str(archive), '-C', str(root)], check=True)
        # Kaggle CUDA 13 may need the driver library specified explicitly.
        drivers = sorted(glob.glob('/usr/lib/x86_64-linux-gnu/libcuda.so*'))
        drivers += glob.glob('/usr/local/cuda/lib64/stubs/libcuda.so')
        extra = [f'-DCUDA_cuda_driver_LIBRARY={drivers[0]}'] if drivers else []
        sp.run(['cmake', '-S', str(source), '-B', str(build), *LLAMA_FLAGS, *extra], check=True)
        sp.run(['cmake', '--build', str(build), '--target', 'llama-server', '-j', '2'], check=True)
        target.mkdir()
        binary = build / 'bin/llama-server'
        for file in (binary, *binary.parent.glob('lib*.so*')):
            shutil.copy2(file, target / file.name, follow_symlinks=True)
        record = {'build': identity, 'version': _version(target),
                  'files': {file.name: _digest(file) for file in target.iterdir()}}
        (target / 'manifest.json').write_text(json.dumps(record, indent=2))
        print(f'LAWVN_LLAMA_BUILD built revision={revision}', flush=True)
    dest = output / 'llama-bin'
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(target, dest)
    return target


def _vram():
    return int(sp.check_output(['nvidia-smi', '-i', '0', '--query-gpu=memory.used',
                                '--format=csv,noheader,nounits'], text=True).strip())


def _measure(feature, call, summarize):
    samples, done = [_vram()], threading.Event()

    def sample():
        while not done.wait(0.2):
            samples.append(_vram())

    worker = threading.Thread(target=sample, daemon=True)
    worker.start()
    start = time.monotonic()
    try:
        result = call()
    finally:
        elapsed = time.monotonic() - start
        done.set()
        worker.join()
    samples.append(_vram())
    print(f'LAWVN_BENCH feature={feature} elapsed_s={elapsed:.2f} {summarize(result, elapsed)} '
          f'gpu_peak_sampled_mib={max(samples)}', flush=True)


def benchmark(origin, headers, model):
    import requests
    from PIL import Image, ImageDraw, ImageFont

    def post(route, **kw):
        with client.post(origin + route, headers=headers, timeout=300, allow_redirects=False, **kw) as resp:
            resp.raise_for_status()
            return resp.json()

    def llm_stats(data, elapsed):
        if not (data['choices'][0]['message'].get('content') or '').strip():
            raise RuntimeError('Benchmark LLM không có phần trả lời')
        tokens = data['usage']['completion_tokens']
        return (f'completion_tokens={tokens} end_to_end_tps={tokens / elapsed:.2f} '
                f"decode_tps={data.get('timings', {}).get('predicted_per_second')}")

    def ocr_stats(data, _):
        if not data['text'].strip():
            raise RuntimeError('Benchmark OCR không có văn bản')
        return f"pages={data['pages']} chars={len(data['text'])}"

    # Tone 440 Hz, mono PCM 16-bit, 1 second. No speech: only checks ASR inference.
    audio = io.BytesIO()
    with wave.open(audio, 'wb') as wav:
        wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        wav.writeframes(b''.join(struct.pack('<h', int(5000 * math.sin(2 * math.pi * 440 * i / 16000)))
                                 for i in range(16000)))
    image = Image.new('RGB', (800, 128), 'white')
    font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 40)
    ImageDraw.Draw(image).text((25, 30), 'Hợp đồng lao động Việt Nam', font=font, fill='black')
    png = io.BytesIO()
    image.save(png, 'PNG')
    payload = {'model': model, 'messages': [{'role': 'user', 'content':
               'Giải thích bằng hai câu tiếng Việt vì sao cần ghi rõ thời hạn trong hợp đồng lao động.'}],
               'temperature': 0, 'max_tokens': 128}
    chat = '/v1/chat/completions'
    with requests.Session() as client:
        client.trust_env = False
        unauth = [('GET', '/health'), ('POST', chat), ('POST', '/asr'), ('POST', '/ocr')]
        for method, route in unauth:
            if client.request(method, origin + route, timeout=5, allow_redirects=False).status_code != 401:
                raise RuntimeError('Gateway không xác nhận xác thực; không mở tunnel')
        _measure('llm', lambda: post(chat, json=payload), llm_stats)
        _measure('asr', lambda: post('/asr', files={'file': ('tone.wav', audio.getvalue(), 'audio/wav')}),
                 lambda data, _: f"audio_s={data['duration_seconds']} chars={len(data['text'])} fixture=tone440")
        _measure('ocr', lambda: post('/ocr', files={'file': ('text.png', png.getvalue(), 'image/png')}), ocr_stats)
