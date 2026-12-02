"""Không gọi converter hoặc nạp mô hình thật."""
import importlib.util
import json
from pathlib import Path

import pytest
from app.agentic_demo import speech

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts' / 'demo'


@pytest.fixture
def bench():
    spec = importlib.util.spec_from_file_location('bench_asr', SCRIPTS / 'bench_asr.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_converter_contract():
    script = (SCRIPTS / 'convert_phowhisper.ps1').read_text(encoding='utf-8')
    for setting in ('ct2-transformers-converter', "'tiny', 'base', 'small'", 'vinai/PhoWhisper-',
                    "--quantization int8", '--copy_files tokenizer.json preprocessor_config.json',
                    r'E:\LawVN-Lab\cache\huggingface', r'E:\LawVN-Lab\models\phowhisper-'):
        assert setting in script


def test_bench_fake_model_and_metrics(bench, tmp_path, monkeypatch):
    (tmp_path / 'a.wav').write_bytes(b'fake')
    (tmp_path / 'a.txt').write_text('tôi   đi', encoding='utf-8-sig')
    (tmp_path / 'b.webm').write_bytes(b'fake')
    events = []
    ticks = iter([1.0, 1.5, 2.0, 2.5, 3.0, 4.0])
    monkeypatch.setattr(bench, 'perf_counter', lambda: next(ticks))
    monkeypatch.setattr(bench, 'ram_percent', lambda: 79.9)
    monkeypatch.setattr(bench, 'peak_rss_bytes', lambda: 12345)
    monkeypatch.setattr(speech, 'warm_model', lambda name: events.append(name))

    def transcribe(data, mime, lang):
        assert lang == 'auto'
        events.append(mime)
        assert data == b'fake'
        return 'tôi đi!', {'duration_s': 2.0}

    monkeypatch.setattr(speech, 'transcribe', transcribe)
    result = bench.measure_model('stub', tmp_path)
    assert events == ['stub', '', '']
    assert result['status'] == 'ok' and result['load_s'] == 0.5 and result['peak_rss_bytes'] == 12345
    a, b = result['files']
    assert a['file'] == 'a.wav' and a['rtf'] == 0.25 and a['cer'] == pytest.approx(1 / 6) and a['wer'] == 0.5
    assert b['file'] == 'b.webm' and b['rtf'] == 0.5 and b['cer'] is b['wer'] is None
    assert 'tôi' not in json.dumps(result, ensure_ascii=False)
    assert bench.edit_distance('xóm', 'xxom') == 2
    assert bench.error_rates(' ', 'text') == (None, None)


@pytest.mark.parametrize('percent,status', [(80.0, 'ram_limit'), (None, 'ram_unavailable')])
def test_bench_ram_gate(bench, tmp_path, monkeypatch, percent, status):
    monkeypatch.setattr(bench, 'ram_percent', lambda: percent)
    monkeypatch.setattr(speech, 'warm_model', lambda _: pytest.fail('must not load model'))
    assert bench.measure_model('stub', tmp_path)['status'] == status


def test_bench_launches_separate_workers_and_writes_reports(bench, tmp_path, monkeypatch):
    child = tmp_path / 'fake_child.py'
    child.write_text(
        'import json, os, sys\n'
        'assert sys.argv[1] == "--worker" and os.environ["HF_HUB_OFFLINE"] == "1"\n'
        'print(json.dumps(dict(model=sys.argv[2], pid=os.getpid(), status="ok", files=[])))\n', encoding='utf-8',
    )
    (tmp_path / 'sample.wav').touch()
    monkeypatch.setattr(bench, 'ram_percent', lambda: 50.0)
    monkeypatch.setattr(bench, 'SCRIPT', child)
    monkeypatch.setattr(bench, 'RESULTS_DIR', tmp_path / 'results')
    assert bench.main(['--models', 'small, E:\\x\\phowhisper-small-ct2', '--dir', str(tmp_path)]) == 0
    [report] = list(bench.RESULTS_DIR.glob('asr-bench-*.json'))
    models = json.loads(report.read_text(encoding='utf-8'))['models']
    assert len({m['pid'] for m in models}) == 2
    assert [m['model'] for m in models] == ['small', r'E:\x\phowhisper-small-ct2']
    assert 'phowhisper-small-ct2' in report.with_suffix('.md').read_text(encoding='utf-8')


def test_bench_parent_stops_after_ram_limit(bench, tmp_path, monkeypatch):
    calls = []
    (tmp_path / 'sample.wav').touch()
    monkeypatch.setattr(bench, 'RESULTS_DIR', tmp_path)
    monkeypatch.setattr(bench, 'run_worker', lambda model, _: (
        calls.append(model) or {'model': model, 'status': 'ram_limit', 'ram_percent': 86, 'files': []}))
    assert bench.main(['--models', 'small,base', '--dir', str(tmp_path)]) == 1
    assert calls == ['small']
