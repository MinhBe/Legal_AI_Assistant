"""Tính lại embedding cho toàn bộ node bằng model thật (M2).

Chạy sau khi đổi EMBEDDER trong .env và cài requirements-ml:
    docker compose exec -e EMBEDDER=vie-v2 -T api python scripts/reembed.py

Bản Vercel (VERCEL_DEMO=true): backfill bằng nhúng băm (EMBEDDER=hashing), chỉ chạy
tay ngoài Function với cờ --apply, và chỉ khi cột vector đã đúng chiều EMBED_DIM.
Trong Function (Vercel/Lambda) script từ chối chạy, kể cả khi có --apply:
    cd /tmp/sach && PYTHONPATH=/path/to/backend python -m scripts.reembed --apply
"""

from __future__ import annotations

import os
import sys

from loguru import logger
from sqlalchemy import select, text, update

from app.config import get_settings
from app.db.base import SessionLocal
from app.db.models import LegalNode
from app.rag.embeddings import embed


def _ctx(n: LegalNode) -> str:
    head = f"Điều {n.article_no}" + (f" ({n.heading})" if n.heading else "")
    if n.level == "article":
        return f"Điều {n.article_no}. {n.heading or ''}. {n.text}".strip()
    if n.level == "clause":
        return f"{head}, Khoản {n.clause_no}: {n.text}"
    return f"{head}, Khoản {n.clause_no}, Điểm {n.point_letter}: {n.text}"


# Biến môi trường chỉ tồn tại khi chạy trong Function; backfill là việc chạy tay bên ngoài.
_FUNCTION_ENV = ("AWS_LAMBDA_FUNCTION_NAME", "AWS_EXECUTION_ENV", "VERCEL")


def _function_marker() -> str:
    """Tên biến môi trường chứng tỏ đang chạy trong Function; rỗng nếu là CLI ngoài."""
    for name in _FUNCTION_ENV:
        if os.environ.get(name):
            return name
    return ""


def _die(msg: str, *args: object) -> int:
    logger.error(msg, *args)
    return 1


def _column_type(db) -> str:
    """Kiểu thực của cột public.legal_node.embedding, ví dụ 'vector(1024)'."""
    row = db.execute(text(
        "SELECT format_type(a.atttypid, a.atttypmod) FROM pg_attribute a"
        " JOIN pg_class c ON c.oid = a.attrelid"
        " JOIN pg_namespace n ON n.oid = c.relnamespace"
        " WHERE n.nspname = 'public' AND c.relname = 'legal_node'"
        " AND a.attname = 'embedding' AND NOT a.attisdropped"
    )).first()
    return row[0] if row else ""


def _demo_backfill() -> int:
    """Backfill nhúng băm trong MỘT transaction: lỗi giữa chừng thì không lưu gì."""
    s = get_settings()
    if s.embedder != "hashing":
        return _die("DEMO: chỉ backfill khi EMBEDDER=hashing (đang là {})", s.embedder)
    if not os.environ.get("DATABASE_URL"):
        return _die("DEMO: thiếu DATABASE_URL trong env — không đoán DSN mặc định")
    db = SessionLocal()
    try:
        ctype = _column_type(db)
        expect = f"vector({s.embed_dim})"
        if ctype != expect:
            return _die("DEMO: cột legal_node.embedding là '{}', cần '{}' — không backfill",
                        ctype, expect)
        nodes = list(db.scalars(select(LegalNode).order_by(LegalNode.node_id)))
        if not nodes:
            return _die("DEMO: không có node nào để backfill")
        logger.info("DEMO backfill: thuật toán=hashing, tokenizer=âm tiết, chiều={}, {} node",
                    s.embed_dim, len(nodes))
        batch = 64
        done = 0
        for i in range(0, len(nodes), batch):
            chunk = nodes[i : i + batch]
            vecs = embed([_ctx(n) for n in chunk])
            for n, v in zip(chunk, vecs, strict=True):
                if len(v) != s.embed_dim:
                    return _die("DEMO: vector sinh sai chiều ({}, cần {}) — hủy, không lưu gì",
                                len(v), s.embed_dim)
                db.execute(update(LegalNode).where(LegalNode.node_id == n.node_id)
                           .values(embedding=v))
            done += len(chunk)
        db.commit()
        logger.info("DEMO backfill xong: hashing/âm tiết, chiều={}, {} dòng", s.embed_dim, done)
        return 0
    except Exception as exc:  # noqa: BLE001 - mọi lỗi đều phải không lưu gì
        db.rollback()
        logger.error("DEMO backfill lỗi ({}), đã rollback toàn bộ", exc.__class__.__name__)
        return 1
    finally:
        db.close()


def main() -> int:
    s = get_settings()
    if s.vercel_demo:
        marker = _function_marker()
        if marker:
            return _die("DEMO: đang chạy trong Function ({}), không backfill — chạy CLI ngoài",
                        marker)
        if "--apply" not in sys.argv[1:]:
            return _die("DEMO: chỉ chạy khi có cờ --apply tường minh")
        return _demo_backfill()
    logger.info("EMBEDDER={} DIM={}", s.embedder, s.embed_dim)
    db = SessionLocal()
    nodes = list(db.scalars(select(LegalNode)))
    logger.info("Tính lại embedding cho {} node...", len(nodes))
    batch = 64
    done = 0
    for i in range(0, len(nodes), batch):
        chunk = nodes[i : i + batch]
        vecs = embed([_ctx(n) for n in chunk])
        for n, v in zip(chunk, vecs, strict=True):
            db.execute(update(LegalNode).where(LegalNode.node_id == n.node_id).values(embedding=v))
        db.commit()
        done += len(chunk)
        if done % 640 == 0 or done == len(nodes):
            logger.info("  {}/{}", done, len(nodes))
    db.close()
    logger.info("Xong.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
