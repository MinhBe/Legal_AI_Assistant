"""Engine + session SQLAlchemy (đồng bộ, psycopg3)."""

from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.config import get_settings

settings = get_settings()

# Bản Vercel (VERCEL_DEMO=true) nối direct tới Neon: mỗi Function tự mở/đóng kết nối,
# không giữ pool theo instance (NullPool). Máy nội bộ giữ pool mặc định như cũ.
_pool_args: dict[str, object] = {"poolclass": NullPool} if settings.vercel_demo else {}

engine = create_engine(settings.sqlalchemy_url, pool_pre_ping=True, future=True, **_pool_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
