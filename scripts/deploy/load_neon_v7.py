"""Nạp corpus công khai đã duyệt vào kho V7 và tùy chọn chấm holdout (không gọi LLM)."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'backend'), str(ROOT / 'scripts/demo')]

from app.agentic_demo.pg_store import PgVectorStore
from app.v55_cloud_rag import build_retriever, connect, encoder


def rows(path):
    with path.open(encoding='utf-8') as stream:
        return [json.loads(line) for line in stream if line.strip()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', type=Path, default=ROOT / 'data/demo/corpus')
    parser.add_argument('--load', action='store_true', help='Ghi lại vector vào nhánh demo riêng.')
    parser.add_argument('--eval', action='store_true', help='Chấm holdout đã có nhãn, không ghi DB.')
    args = parser.parse_args()
    if not (args.load or args.eval):
        parser.error('Chọn --load hoặc --eval.')
    with connect() as db:
        if args.load:
            # Loader có thể cần thời gian lâu cho DDL/lô dữ liệu; Function vẫn giữ timeout ngắn.
            db.execute('SET statement_timeout = 0')
            n = PgVectorStore(db, encoder()).index(rows(args.corpus / 'chunks.jsonl'))
            print(f'Đã nạp {n} đoạn.')
        if args.eval:
            from eval_retrieval import evaluate

            cases = [r for r in rows(args.corpus / 'eval.jsonl')
                     if r['split'] == 'holdout' and r['expected_chunk_ids']]
            with db.transaction():
                db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
                retriever = build_retriever(db)
                print(json.dumps({'scored': len(cases), 'metrics': {
                    p: evaluate(retriever, cases, 'all', p) for p in ('all', 'current')
                }}, indent=2))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - không ghi thông tin kết nối DB.
        sys.exit(f'Nạp/đo V7 thất bại ({type(exc).__name__}); kiểm tra artifact, corpus và database.')
