"""Tạo bảng vận hành và cập nhật bốn tài khoản demo từ env (không in giá trị)."""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'backend'))

from app.v55_cloud_auth import DDL, DEMO_DDL, ROLES, password_hash, valid_password
from app.v55_cloud_rag import connect


def seed(passwords):
    if any(not 16 <= len(p) <= 256 for p in passwords.values()) or len(set(passwords.values())) != len(ROLES):
        raise ValueError('Đặt bốn mật khẩu demo khác nhau, dài 16–256 ký tự.')
    with connect() as db, db.transaction():
        for sql in DDL:
            db.execute(sql)
        for role, password in passwords.items():
            row = db.execute('SELECT password_hash FROM agentic_demo.cloud_accounts WHERE username=%s',
                             (role,)).fetchone()
            if row and valid_password(password, row[0]):
                continue
            db.execute('''INSERT INTO agentic_demo.cloud_accounts VALUES (%s,%s,%s) ON CONFLICT (username)
                          DO UPDATE SET role=excluded.role, password_hash=excluded.password_hash''',
                       (role, role, password_hash(password)))


def migrate_public_demo():
    with connect() as db, db.transaction():
        db.execute(DDL[0])
        for sql in DEMO_DDL:
            db.execute(sql)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-demo-schema', action='store_true', help='Chỉ tạo bảng demo công khai, không đổi tài khoản.')
    args = parser.parse_args()
    try:
        if args.public_demo_schema:
            migrate_public_demo()
        else:
            seed({role: os.environ[f'LAWVN_DEMO_{role.upper()}_PASSWORD'] for role in ROLES})
    except (KeyError, ValueError, RuntimeError) as exc:
        sys.exit(f'Seed tài khoản thất bại ({type(exc).__name__}); kiểm tra cấu hình.')
    except Exception:  # noqa: BLE001 - không ghi thông tin kết nối DB.
        sys.exit('Seed tài khoản thất bại; không có chi tiết cơ sở dữ liệu trong log.')
    print('Đã tạo bảng demo công khai.' if args.public_demo_schema else 'Đã chuẩn bị bảng vận hành và tài khoản demo.')
