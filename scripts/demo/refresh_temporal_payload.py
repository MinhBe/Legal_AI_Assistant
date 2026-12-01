"""Đồng bộ payload hiệu lực trên index sẵn có, không nạp mô hình E5."""
import argparse
import os
import sys

from build_corpus import DEMO, ROOT, jsonl

sys.path.insert(0, str(ROOT / 'backend'))

from app.agentic_demo.refresh_payload import refresh_pg, refresh_qdrant
from app.agentic_demo.retriever import connect_qdrant


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('backend', choices=('qdrant', 'pgvector'))
    args = parser.parse_args()
    chunks = list(jsonl(DEMO / 'corpus/chunks.jsonl'))
    if args.backend == 'qdrant':
        client = connect_qdrant()
        try:
            count = refresh_qdrant(client, chunks)
        finally:
            client.close()
    else:
        import psycopg

        if not all(os.getenv(key) for key in ('PGHOST', 'PGPORT', 'PGDATABASE', 'PGUSER')):
            raise RuntimeError('Cần PGHOST, PGPORT, PGDATABASE, PGUSER cho DB staging đã xác nhận.')
        try:
            with psycopg.connect(connect_timeout=5, autocommit=True) as connection:
                count = refresh_pg(connection, chunks)
        except psycopg.Error:
            raise RuntimeError('Không cập nhật được pgvector; kiểm tra kết nối và quyền DB staging.') from None
    print(f'{args.backend}: {count} payloads; không embed lại.')


if __name__ == '__main__':
    try:
        main()
    except RuntimeError as exc:
        sys.exit(str(exc))
