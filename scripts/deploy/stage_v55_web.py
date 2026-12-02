"""Dựng bản static preview trỏ đúng API đã chọn, không sửa cấu hình repo hay gọi Vercel."""
import argparse
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def stage(output, api_origin):
    output.mkdir(parents=True, exist_ok=False)
    relative = Path('deploy/app-v55')
    source = ROOT / relative
    target = output / relative
    target.mkdir(parents=True)
    for name in ('index.html', 'cloud-v55.js'):
        shutil.copyfile(source / name, target / name)
    config = json.loads((source / 'vercel.json').read_text(encoding='utf-8'))
    config['rewrites'] = [{'source': '/api/:path*', 'destination': api_origin + '/api/:path*'}]
    (target / 'vercel.json').write_text(json.dumps(config, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--api-origin', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.vercel\.app', args.api_origin):
        parser.error('Dùng origin HTTPS của deployment Vercel, không kèm path, query hoặc thông tin xác thực.')
    stage(args.output, args.api_origin)
