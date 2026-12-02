"""Import a private Kaggle endpoint announcement; the bearer stays in the environment."""
import argparse
import hashlib
import hmac
import os
import re
import sys
import tempfile
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parents[2] / 'data/demo/kaggle'
ANNOUNCEMENT = re.compile(
    r'\bLAWVN_ENDPOINT url=(https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.trycloudflare\.com) '
    r'key_sha256=([0-9a-f]{8})(?: features=llm,asr,ocr)?[ \t]*$', re.MULTILINE,
)


def parse_endpoint(log: str, key: str) -> str:
    if not re.fullmatch(r'[0-9a-f]{64}', key):
        raise ValueError('Thiếu khóa hex 32 byte trong biến môi trường đã chọn.')
    lines = re.findall(r'\bLAWVN_ENDPOINT\b', log)
    matches = ANNOUNCEMENT.findall(log)
    if len(lines) != 1 or len(matches) != 1:
        raise ValueError('Log phải có đúng một dòng LAWVN_ENDPOINT hợp lệ.')
    url, fingerprint = matches[0]
    expected = hashlib.sha256(key.encode()).hexdigest()[:8]
    if not hmac.compare_digest(fingerprint, expected):
        raise ValueError('Fingerprint không khớp với khóa đã cấu hình.')
    return url


def publish_neon(url: str) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))
    from app.v55_cloud_rag import connect

    with connect() as db:
        db.execute('''INSERT INTO agentic_demo.runtime_config (key, value) VALUES ('unicorn_endpoint', %s)
                      ON CONFLICT (key) DO UPDATE SET value=excluded.value''', (url,))


def main(log: Path, output: Path, *, sync_neon: bool = False) -> int:
    key_env = os.getenv('DEMO_PRIMARY_LLM_KEY_ENV') or 'LAWVN_UNICORN_KEY'
    try:
        raw = log.read_bytes()
        charset = 'utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
        text = raw.decode(charset).replace('\r\n', '\n')
        url = parse_endpoint(text, os.getenv(key_env, ''))
        output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', encoding='ascii', dir=output.parent, delete=False) as tmp:
            temp_path = Path(tmp.name)
            tmp.write(f'DEMO_PRIMARY_LLM_URL={url}/v1\nDEMO_PRIMARY_LLM_MODEL=unicorn-r3\n')
        try:
            temp_path.replace(output)
        finally:
            temp_path.unlink(missing_ok=True)
    except (OSError, UnicodeError):
        print('Không đọc được log hoặc không ghi được cấu hình endpoint.', file=sys.stderr)
        return 1
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if sync_neon and os.getenv('NEON_DATABASE_URL'):
        try:
            publish_neon(url)
        except Exception:  # noqa: BLE001 - không ghi thông tin kết nối DB.
            print('Đã ghi cấu hình local, nhưng chưa đồng bộ runtime_config; kiểm tra kết nối/quyền Neon.',
                  file=sys.stderr)
            return 1
        print('Đã đồng bộ endpoint Kaggle lên runtime_config.')
    print('Đã cập nhật cấu hình Kaggle (không chứa khóa).')
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', nargs='?', type=Path, default=DIRECTORY / 'serve.log')
    parser.add_argument('--output', type=Path, default=DIRECTORY / 'endpoint.env')
    parser.add_argument('--sync-neon', action='store_true', help='Đồng bộ nếu có NEON_DATABASE_URL.')
    args = parser.parse_args()
    raise SystemExit(main(args.log, args.output, sync_neon=args.sync_neon))
