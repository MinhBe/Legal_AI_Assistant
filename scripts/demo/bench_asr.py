"""Bench ASR offline: một worker mới cho mỗi model, không lưu bản chép hoặc bản đối chiếu."""
import argparse
import json
import os
import subprocess
import sys
import unicodedata
from datetime import date
from pathlib import Path
from time import perf_counter

SCRIPT = Path(__file__).resolve()
BACKEND = SCRIPT.parents[2] / 'backend'
HF_HOME = r'E:\LawVN-Lab\cache\huggingface'
RESULTS_DIR = Path(r'E:\LawVN-Lab\experiments\interview-demo\results')
AUDIO_SUFFIXES = {'.wav', '.webm', '.ogg', '.opus', '.flac', '.m4a', '.mp3', '.mp4'}
RAM_START_LIMIT = 80.0
RAM_LIMIT = 85.0


def edit_distance(a, b):
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        row = [i]
        for j, right in enumerate(b, 1):
            row.append(min(previous[j] + 1, row[-1] + 1, previous[j - 1] + (left != right)))
        previous = row
    return previous[-1]


def error_rates(reference, hypothesis):
    ref, hyp = (' '.join(unicodedata.normalize('NFC', text).split()) for text in (reference, hypothesis))
    if not ref:
        return None, None
    words = ref.split()
    return edit_distance(ref, hyp) / len(ref), edit_distance(words, hyp.split()) / len(words)


def ram_percent():
    try:
        import psutil
    except ImportError:
        if sys.platform == 'win32':
            import ctypes

            class MemoryStatus(ctypes.Structure):
                # MEMORYSTATUSEX: hai DWORD và bảy DWORDLONG.
                _fields_ = [('length', ctypes.c_uint32), ('load', ctypes.c_uint32),
                            ('memory', ctypes.c_uint64 * 7)]

            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                total, available = status.memory[:2]
                return (total - available) * 100 / total if total else None
        if sys.platform == 'linux':
            try:
                values = {line.split(':')[0]: int(line.split()[1])
                          for line in Path('/proc/meminfo').read_text().splitlines()
                          if line.startswith(('MemTotal:', 'MemAvailable:'))}
                return 100 * (1 - values['MemAvailable'] / values['MemTotal'])
            except (OSError, KeyError, ValueError, ZeroDivisionError):
                pass
        return None  # Không thể xác nhận đủ RAM: không nạp model.
    status = psutil.virtual_memory()
    return (status.total - status.available) * 100 / status.total if status.total else None


def peak_rss_bytes():
    if sys.platform == 'win32':
        try:
            import psutil
        except ImportError:
            return None
        return getattr(psutil.Process().memory_info(), 'peak_wset', None)
    try:
        import resource
    except ImportError:
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == 'darwin' else peak * 1024


def audio_files(directory):
    return sorted(p for p in directory.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_SUFFIXES)


def measure_model(name, directory):
    from app.agentic_demo import speech

    files = audio_files(directory)
    ram = ram_percent()
    result = {'model': name, 'ram_percent': ram, 'load_s': None, 'peak_rss_bytes': None, 'files': []}
    if ram is None or ram >= RAM_START_LIMIT:
        return {**result, 'status': 'ram_unavailable' if ram is None else 'ram_limit'}
    try:
        start = perf_counter()
        speech.warm_model(name)  # Nạp cache một lần; tách thời gian nạp khỏi RTF của từng tệp.
        result['load_s'] = perf_counter() - start
    except Exception as exc:  # Chỉ ghi loại lỗi, không ghi nội dung ngoại lệ.
        return {**result, 'status': 'load_error', 'error_type': type(exc).__name__,
                'peak_rss_bytes': peak_rss_bytes()}

    for path in files:
        row = {'file': path.name, 'cer': None, 'wer': None}
        try:
            with path.open('rb') as media:
                data = media.read(speech.AUDIO_LIMIT + 1)
            start = perf_counter()
            text, info = speech.transcribe(data, '', 'auto')
            elapsed, duration = perf_counter() - start, info['duration_s']
            row.update(duration_s=duration, elapsed_s=elapsed, rtf=elapsed / duration if duration > 0 else None)
            reference = path.with_suffix('.txt')
            if reference.is_file():
                row['cer'], row['wer'] = error_rates(reference.read_text(encoding='utf-8-sig'), text)
        except Exception as exc:  # Giữ kết quả các tệp khác khi một tệp lỗi.
            row['error_type'] = type(exc).__name__
        result['files'].append(row)
    return {**result, 'peak_rss_bytes': peak_rss_bytes(),
            'status': 'partial' if any('error_type' in row for row in result['files']) else 'ok'}


def guarded_worker(script, args):
    ram = ram_percent()
    if ram is None or ram >= RAM_START_LIMIT:
        return {'status': 'ram_unavailable' if ram is None else 'ram_limit', 'ram_percent': ram}
    env = {**os.environ, 'HF_HUB_OFFLINE': '1'}
    env.setdefault('HF_HOME', HF_HOME)
    with subprocess.Popen([sys.executable, '-X', 'utf8', str(script), *args], env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace') as worker:
        while True:
            try:
                stdout, _ = worker.communicate(timeout=0.2)
                break
            except subprocess.TimeoutExpired:
                ram = ram_percent()
                if ram is None or ram >= RAM_LIMIT:
                    worker.kill()
                    worker.communicate()
                    return {'status': 'ram_unavailable' if ram is None else 'ram_limit', 'ram_percent': ram}
        if worker.returncode == 0:
            try:
                return json.loads(stdout)
            except json.JSONDecodeError:
                pass
        return {'status': 'worker_error', 'exit_code': worker.returncode}


def run_worker(name, directory):
    return {'model': name, 'files': [], **guarded_worker(SCRIPT, ['--worker', name, '--dir', str(directory)])}


def write_reports(day, results, directory):
    directory.mkdir(parents=True, exist_ok=True)
    base = directory / f'asr-bench-{day}'
    base.with_suffix('.json').write_text(json.dumps({'date': day, 'models': results}, ensure_ascii=False, indent=2)
                                        + '\n', encoding='utf-8')

    def fmt(value, scale=1):
        return '—' if value is None else f'{value / scale:.3f}'

    lines = [f'# ASR bench — {day}', '',
             'RTF = thời gian chuyển định dạng và chép lời / thời lượng audio. '
             'CER/WER là tỷ lệ sau NFC và gộp khoảng trắng, giữ nguyên dấu câu và hoa/thường.', '']
    for model in results:
        lines += [f"## {model['model']}", '', f"- Trạng thái: `{model['status']}`",
                  f"- RAM hệ thống trước khi nạp (%): {fmt(model.get('ram_percent'))}",
                  f"- Nạp (s): {fmt(model.get('load_s'))}",
                  f"- RSS đỉnh (MiB): {fmt(model.get('peak_rss_bytes'), 1024**2)}", '']
        if model['files']:
            lines += ['| Tệp | Audio (s) | Xử lý (s) | RTF | CER | WER | Lỗi |',
                      '|---|---:|---:|---:|---:|---:|---|']
            for row in model['files']:
                name = row['file'].replace('|', r'\|').replace('\n', ' ')
                values = [fmt(row.get(key)) for key in ('duration_s', 'elapsed_s', 'rtf', 'cer', 'wer')]
                lines.append('| ' + ' | '.join([name, *values, row.get('error_type', '')]) + ' |')
            lines.append('')
    base.with_suffix('.md').write_text('\n'.join(lines), encoding='utf-8')
    return base


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--models', help='Tên cache hoặc thư mục CT2, cách nhau bằng dấu phẩy.')
    mode.add_argument('--worker', help=argparse.SUPPRESS)
    parser.add_argument('--dir', required=True, type=Path)
    parser.add_argument('--results-dir', type=Path, default=RESULTS_DIR)
    args = parser.parse_args(argv)
    if args.worker is not None:
        os.environ['HF_HUB_OFFLINE'] = '1'
        os.environ.setdefault('HF_HOME', HF_HOME)
        os.environ['DEMO_ASR_MODEL_VI'] = args.worker
        os.environ['DEMO_ASR_MODEL_OTHER'] = args.worker
        sys.path.insert(0, str(BACKEND))
        print(json.dumps(measure_model(args.worker, args.dir)))
        return 0

    models = [name.strip() for name in args.models.split(',')]
    if not all(models) or not args.dir.is_dir() or not audio_files(args.dir):
        parser.error('Cần danh sách model hợp lệ và thư mục có tệp audio.')
    results = []
    for name in models:
        result = run_worker(name, args.dir)
        results.append(result)
        if result['status'] in {'ram_limit', 'ram_unavailable'}:
            break
    path = write_reports(date.today().isoformat(), results, args.results_dir)
    print(f'{path}.{{json,md}}')
    return int(any(result['status'] != 'ok' for result in results))


if __name__ == '__main__':
    raise SystemExit(main())
