"""Bootstrap kho demo Vercel (VERCEL-003): bảng vận hành + đúng một tài khoản demo + một đăng ký mẫu.

Chạy MỘT lần ngoài Function, trên DB demo cô lập đã restore snapshot:

    PYTHONPATH=backend python -m scripts.bootstrap_vercel_demo

Biến môi trường bắt buộc (không đọc .env, không đọc tệp khoá): `VERCEL_DEMO=true`,
`AUTH_REQUIRED=true`, `DATABASE_URL` đặt tường minh, `AUTH_SECRET` không rỗng,
`DEMO_LOGIN_USERNAME`, `DEMO_LOGIN_PASSWORD`. Lỗi chỉ nêu tên biến/lý do, không in giá trị.
Script không sửa row/schema snapshot, không restore/drop/reset, không sửa role DB, không đổi URL.
"""

from __future__ import annotations

import json
import os
import re
import sys

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

DEMO_ROLE = "vercel_demo"
SUB_NAME = "Theo dõi lao động (demo)"
SUB_DOMAIN = "lao_dong"

_USERNAME_RE = re.compile(r"[A-Za-z0-9_.-]{1,32}")
_REQUIRED = (
    "VERCEL_DEMO",
    "AUTH_REQUIRED",
    "DATABASE_URL",
    "AUTH_SECRET",
    "DEMO_LOGIN_USERNAME",
    "DEMO_LOGIN_PASSWORD",
)


class ConfigError(Exception):
    """Sai cấu hình đầu vào — dừng trước khi kết nối DB."""


class SnapshotMissing(Exception):
    """DB chưa có snapshot hợp lệ — dừng trước khi bổ sung bảng."""


class SeedRefused(Exception):
    """Không ghi đè dữ liệu đã có (tài khoản khác vai trò/mật khẩu)."""


def _env(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def _truthy(name: str) -> bool:
    return _env(name).lower() in {"1", "true", "yes", "on"}


def _validate() -> tuple[str, str]:
    """Kiểm đầu vào trước khi chạm DB; lỗi chỉ nêu tên biến và lý do."""
    for name in _REQUIRED:
        if not _env(name):
            raise ConfigError(f"thiếu biến môi trường {name}")
    if not _truthy("VERCEL_DEMO"):
        raise ConfigError("VERCEL_DEMO phải bằng true")
    if not _truthy("AUTH_REQUIRED"):
        raise ConfigError("AUTH_REQUIRED phải bằng true (tài khoản demo cần đăng nhập)")

    username = _env("DEMO_LOGIN_USERNAME")
    password = os.environ.get("DEMO_LOGIN_PASSWORD") or ""
    if not _USERNAME_RE.fullmatch(username):
        raise ConfigError("DEMO_LOGIN_USERNAME phải dài 1-32 ký tự thuộc [A-Za-z0-9_.-]")
    if not password.strip():
        raise ConfigError("DEMO_LOGIN_PASSWORD không được rỗng")
    if password == username:
        raise ConfigError("DEMO_LOGIN_PASSWORD không được trùng DEMO_LOGIN_USERNAME")

    from app.auth.roles import ACCOUNTS

    if username.lower() in {name.lower() for name in ACCOUNTS}:
        raise ConfigError("DEMO_LOGIN_USERNAME trùng tên tài khoản nội bộ trong ACCOUNTS")
    return username, password


def _check_snapshot(engine) -> None:
    """Snapshot phải có kho luật, tin mẫu và mẫu văn bản đã khoá trước khi bổ sung bảng."""
    from app.db.models import DocTemplate, DocTemplateVersion, IntelItem, LegalNode

    with Session(engine) as db:
        if not db.scalar(select(func.count()).select_from(LegalNode)):
            raise SnapshotMissing("snapshot thiếu legal_node (kho luật trống)")
        if not db.scalar(select(func.count()).select_from(IntelItem)):
            raise SnapshotMissing("snapshot thiếu intel_item (không có tin mẫu)")
        locked = db.execute(
            select(DocTemplate.id)
            .join(
                DocTemplateVersion,
                (DocTemplateVersion.template_id == DocTemplate.id)
                & (DocTemplateVersion.version == DocTemplate.locked_version)
                & DocTemplateVersion.locked.is_(True),
            )
            .limit(1)
        ).first()
        if locked is None:
            raise SnapshotMissing(
                "snapshot chưa có mẫu văn bản trỏ tới phiên bản đã khoá (doc_template + doc_template_version)"
            )


def _seed(db: Session, username: str, password: str) -> tuple[int, bool, bool]:
    """Một giao dịch: tài khoản demo + đăng ký theo dõi mẫu; chạy lại không nhân bản."""
    from app.auth import accounts
    from app.db.models import AppUser
    from app.intel import subscribe

    row = db.get(AppUser, username)
    created_user = row is None
    if row is None:
        accounts.create_user(db, username, password, DEMO_ROLE)
        db.flush()
    else:
        if row.role != DEMO_ROLE:
            raise SeedRefused("DEMO_LOGIN_USERNAME đã có trong app_user với vai trò khác — không ghi đè")
        if accounts.verify(db, username, password) is None:
            raise SeedRefused("DEMO_LOGIN_USERNAME đã có trong app_user với mật khẩu khác — không ghi đè")

    owner = subscribe.owner_of({"username": username})
    sub = db.scalar(
        select(subscribe.IntelSubscription)
        .where(subscribe.IntelSubscription.owner == owner)
        .where(subscribe.IntelSubscription.name == SUB_NAME)
        .order_by(subscribe.IntelSubscription.id)
    )
    created_sub = sub is None
    if sub is None:
        sub = subscribe.IntelSubscription(
            owner=owner,
            name=SUB_NAME,
            domains=json.dumps([SUB_DOMAIN]),
            keywords=json.dumps([]),
        )
        db.add(sub)
        db.flush()
    # Đã có đăng ký cùng owner/tên: giữ nguyên, không đặt lại seen_until.
    db.commit()
    return sub.id, created_user, created_sub


def main() -> int:
    try:
        username, password = _validate()
    except ConfigError as exc:
        print(f"bootstrap: lỗi cấu hình — {exc}", file=sys.stderr)
        return 2

    # Import sau khi kiểm env: chỉ phần cần dùng, và model intel để có metadata đầy đủ.
    from app.auth import roles, tokens
    from app.db import base
    from app.db.models import (  # noqa: F401  (đăng ký metadata)
        AnswerRecord,
        AppUser,
        DutyStatus,
        ReviewCase,
        UsageCount,
    )
    from app.intel import subscribe

    if DEMO_ROLE not in roles.ROLES:
        print(f"bootstrap: roles.py thiếu vai trò {DEMO_ROLE}", file=sys.stderr)
        return 2
    try:
        tokens.secret()  # khóa ký phải lấy từ AUTH_SECRET; nhánh demo không dùng tệp khoá
    except RuntimeError as exc:
        print(f"bootstrap: lỗi cấu hình — {exc}", file=sys.stderr)
        return 2

    engine = base.engine
    try:
        _check_snapshot(engine)
    except SnapshotMissing as exc:
        print(f"bootstrap: {exc}", file=sys.stderr)
        return 3
    except SQLAlchemyError as exc:
        print(
            f"bootstrap: không đọc được snapshot qua DATABASE_URL ({type(exc).__name__}) — đã restore chưa?",
            file=sys.stderr,
        )
        return 3

    needed = [
        AppUser.__table__,
        UsageCount.__table__,
        AnswerRecord.__table__,  # trước ReviewCase vì có khóa ngoại answer_record.id
        ReviewCase.__table__,
        DutyStatus.__table__,
        subscribe.IntelSubscription.__table__,
    ]
    try:
        base.Base.metadata.create_all(engine, tables=needed, checkfirst=True)
        with Session(engine) as db:
            sub_id, created_user, created_sub = _seed(db, username, password)
    except SeedRefused as exc:
        print(f"bootstrap: {exc}", file=sys.stderr)
        return 4
    except SQLAlchemyError as exc:
        print(f"bootstrap: lỗi DB ({type(exc).__name__}) — không ghi gì", file=sys.stderr)
        return 5

    print(
        "bootstrap ok: "
        f"user={'tạo mới' if created_user else 'đã có'} role={DEMO_ROLE} "
        f"subscription={sub_id} ({'tạo mới' if created_sub else 'đã có'})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
