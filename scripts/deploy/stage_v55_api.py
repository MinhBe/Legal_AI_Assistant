"""Dựng cây Vercel chỉ chứa code cloud và artifact E5 đã kiểm; không chạy CLI Vercel."""
import argparse
import gzip
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / 'backend'
DEPLOY = ROOT / 'deploy/api-v55'
FILES = (
    'app/__init__.py', 'app/config.py',
    'app/agent/__init__.py', 'app/agent/guard.py', 'app/gateway/__init__.py', 'app/gateway/pii.py',
    'app/obs/__init__.py', 'app/obs/metrics.py', 'app/legal_b/local_model_catalog.py',
    'app/agentic_demo/__init__.py', 'app/agentic_demo/pg_store.py', 'app/agentic_demo/retriever.py',
    'app/agentic_demo/retrieval_types.py', 'app/agentic_demo/temporal.py', 'app/agentic_demo/generation.py',
    'app/agentic_demo/guard.py', 'app/agentic_demo/forms/__init__.py', 'app/agentic_demo/forms/content.py',
    'app/agentic_demo/forms/convert.py', 'app/agentic_demo/forms/extract.py', 'app/agentic_demo/forms/schema.py',
    'app/v55_cloud.py', 'app/v55_cloud_auth.py', 'app/v55_cloud_forms.py', 'app/v55_cloud_llm.py',
    'app/v55_cloud_rag.py',
)
ARTIFACTS = ('model.onnx', 'tokenizer.json')
ORT = 'onnxruntime==1.22.1'


def stage_ort(target):
    # Wheel CPU chính thức cho Lambda x86_64/Python 3.12. Chỉ đóng gói inference,
    # không lấy quantization, transformers, symbolic shape inference hay datasets.
    with TemporaryDirectory(dir=target.parent) as temp:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check', '--quiet',
                        '--target', temp, '--no-deps', '--no-compile', '--only-binary=:all:',
                        '--platform', 'manylinux_2_27_x86_64', '--python-version', '3.12',
                        '--implementation', 'cp', '--abi', 'cp312', ORT], check=True)
        wheel = Path(temp) / 'onnxruntime'
        dest = target / 'cloud_vendor/onnxruntime'
        dest.mkdir(parents=True)
        for name in ('__init__.py', 'LICENSE', 'ThirdPartyNotices.txt'):
            shutil.copyfile(wheel / name, dest / name)
        shutil.copytree(wheel / 'capi', dest / 'capi', ignore=shutil.ignore_patterns('__pycache__'))


def stage(output):
    artifacts = BACKEND / 'cloud_models/e5-int8'
    if not all((artifacts / name).is_file() for name in ARTIFACTS):
        raise SystemExit('Thiếu E5 int8; chạy export_e5_int8.py trước.')
    output.mkdir(parents=True, exist_ok=False)  # Không đụng staging/link cũ.
    target = output  # Project lawvn-api có Root Directory là `.`.
    for name in FILES:
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BACKEND / name, path)
    for name in ('index.py', 'vercel.json'):
        shutil.copyfile(DEPLOY / name, target / name)
    shutil.copyfile(BACKEND / 'requirements-vercel.txt', target / 'requirements.txt')
    (target / 'cloud_data').mkdir()
    shutil.copyfile(ROOT / 'data/guard_terms.yaml', target / 'cloud_data/guard_terms.yaml')
    model_target = target / 'cloud_models/e5-int8'
    model_target.mkdir(parents=True)
    for name in ARTIFACTS:
        with (
            (artifacts / name).open('rb') as orig,
            (model_target / (name + '.gz')).open('wb') as raw,
            gzip.GzipFile(fileobj=raw, filename='', mode='wb', mtime=0, compresslevel=6) as result,
        ):
            shutil.copyfileobj(orig, result)
    stage_ort(target)
    (target / '.python-version').write_text('3.12\n', encoding='ascii')
    size = sum(path.stat().st_size for path in target.rglob('*') if path.is_file())
    print(f'Cây cloud: {size:,} bytes (chưa bao gồm dependency).')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='Thư mục staging mới; Root Directory của project Vercel là `.`.')
    stage(parser.parse_args().output)
