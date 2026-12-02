"""Tài khoản demo, cookie ký, kiểm Origin và quota dùng chung giữa các Function."""
import hashlib
import hmac
import logging
import os
import re
import secrets
import time
from ipaddress import ip_address
from threading import Lock
from uuid import UUID

from fastapi import HTTPException, Request

from app.v55_cloud_rag import connect

COOKIE = 'lawvn_v55_session'
TTL = 4 * 3600
USERNAME = r'[a-z0-9][a-z0-9_-]{0,39}'
ROLES = ('admin', 'lawyer', 'customer', 'dev')
LOG = logging.getLogger(__name__)
MAIN_ORIGIN = 'https://tuvanluat.vercel.app'
HTTPS_ORIGIN = re.compile(r'https://[a-z0-9.-]+(?::[0-9]{1,5})?', re.IGNORECASE)
DEMO_DATA = ('demo_templates', 'demo_feedback', 'demo_fills')
_CLEANUP_LOCK = Lock()
_cleanup_after = 0.0
DEMO_DDL = (
    '''CREATE TABLE IF NOT EXISTS agentic_demo.demo_templates (
       id uuid PRIMARY KEY, metadata jsonb NOT NULL, word bytea NOT NULL,
       demo_session uuid NOT NULL, approved boolean NOT NULL DEFAULT false,
       hidden boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now())''',
    '''CREATE TABLE IF NOT EXISTS agentic_demo.demo_feedback (
       demo_session uuid NOT NULL, answer_id uuid NOT NULL, rating text NOT NULL,
       created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (demo_session, answer_id))''',
    '''CREATE TABLE IF NOT EXISTS agentic_demo.demo_fills (
       id uuid PRIMARY KEY, demo_session uuid NOT NULL, template_id uuid NOT NULL,
       created_at timestamptz NOT NULL DEFAULT now())''',
    '''CREATE TABLE IF NOT EXISTS agentic_demo.demo_uploads (
       day date PRIMARY KEY, hits integer NOT NULL)''',
    *(f'CREATE INDEX IF NOT EXISTS {table}_expiry ON agentic_demo.{table} (created_at)' for table in DEMO_DATA),
    *(f'CREATE INDEX IF NOT EXISTS {table}_session ON agentic_demo.{table} (demo_session)'
      for table in ('demo_templates', 'demo_fills')),
)
# Hostname Vercel có 1 nhãn tối đa 63 ký tự trước `.vercel.app`.
ENG17_PREVIEW_ORIGIN = re.compile(r'https://lawvn-[a-z0-9](?:[a-z0-9-]{0,49}[a-z0-9])?-eng17\.vercel\.app')
DDL = (
    'CREATE SCHEMA IF NOT EXISTS agentic_demo',
    '''CREATE TABLE IF NOT EXISTS agentic_demo.cloud_accounts (
       username text PRIMARY KEY, role text NOT NULL CHECK (role IN ('admin','lawyer','customer','dev')),
       password_hash text NOT NULL)''',
    '''CREATE TABLE IF NOT EXISTS agentic_demo.cloud_limits (
       bucket text NOT NULL, window_start bigint NOT NULL, hits integer NOT NULL,
       PRIMARY KEY (bucket, window_start))''',
    '''CREATE INDEX IF NOT EXISTS cloud_limits_window ON agentic_demo.cloud_limits (window_start)''',
    '''CREATE TABLE IF NOT EXISTS agentic_demo.runtime_config (key text PRIMARY KEY, value text NOT NULL)''',
    '''CREATE TABLE IF NOT EXISTS agentic_demo.cloud_templates (
       id uuid PRIMARY KEY, metadata jsonb NOT NULL, word bytea NOT NULL,
       approved boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now())''',
    '''CREATE TABLE IF NOT EXISTS agentic_demo.cloud_feedback (
       id uuid PRIMARY KEY, username text NOT NULL, answer_id uuid NOT NULL, rating text NOT NULL,
       created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (username, answer_id))''',
)


def password_hash(password, salt=None):
    salt = secrets.token_bytes(16) if salt is None else salt
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2)
    return f'{salt.hex()}:{digest.hex()}'


def valid_password(password, stored):
    salt = bytes.fromhex(stored.split(':', 1)[0]) if stored else bytes(16)
    computed = password_hash(password, salt)
    return hmac.compare_digest(computed, stored or '')


def _sign(raw):
    secret = os.getenv('LAWVN_SESSION_SECRET', '').encode()
    if len(secret) < 32:
        raise HTTPException(503, 'Chưa cấu hình xác thực.')
    return hmac.digest(secret, raw.encode(), 'sha256').hex()


def public_demo():
    return os.getenv('LAWVN_PUBLIC_DEMO', '').strip().lower() == 'true'


def issue(username, *, demo=False):
    # The reserved prefix is outside USERNAME, so password login can't mint demo identities.
    identity = f'~{username}' if demo else username
    raw = f'{identity}.{int(time.time()) + TTL}.{secrets.token_hex(16)}'
    return f'{raw}.{_sign(raw)}'


def _claims(value):
    parts = value.split('.')
    if (len(parts) != 4 or not (re.fullmatch(USERNAME, parts[0]) or parts[0] in {f'~{r}' for r in ROLES})
            or not re.fullmatch(r'[0-9]{1,12}', parts[1])
            or not re.fullmatch(r'[0-9a-f]{32}', parts[2]) or not re.fullmatch(r'[0-9a-f]{64}', parts[3])):
        return None
    if not time.time() < int(parts[1]) <= time.time() + TTL:
        return None
    return (parts[0], UUID(hex=parts[2])) if hmac.compare_digest(parts[3], _sign('.'.join(parts[:3]))) else None


def decode(value):
    claims = _claims(value)
    return claims[0] if claims else None


def actor(request: Request, *roles):
    claims = _claims(request.cookies.get(COOKIE, ''))
    if not claims or (claims[0].startswith('~') and not public_demo()):
        raise HTTPException(401, 'Vui lòng đăng nhập.')
    username, session_id = claims
    if username.startswith('~'):
        role = username[1:]
        if roles and role not in roles:
            raise HTTPException(403, 'Tài khoản không có quyền thao tác.')
        return {'username': role, 'role': role, 'demo_session': session_id}
    with connect() as db:
        row = db.execute('SELECT role FROM agentic_demo.cloud_accounts WHERE username=%s', (username,)).fetchone()
    if not row:
        raise HTTPException(401, 'Tài khoản không khả dụng.')
    if roles and row[0] not in roles:
        raise HTTPException(403, 'Tài khoản không có quyền thao tác.')
    return {'username': username, 'role': row[0]}


def require_origin(request):
    # Rewrite đổi Host sang API; Origin vẫn là trang web gửi yêu cầu.
    origin = request.headers.get('origin')
    allowed = {s.strip() for s in os.getenv('LAWVN_ALLOWED_ORIGINS', '').split(',') if s.strip()}
    if origin == MAIN_ORIGIN and os.getenv('VERCEL') == '1':
        # Exact alias owned by the existing LawVN production site; never trust Host/forwarded Host.
        LOG.warning('lawvn_origin configured=%s', sorted(s for s in allowed if HTTPS_ORIGIN.fullmatch(s)))
        return
    if origin in allowed:
        return
    if origin and os.getenv('VERCEL') == '1' and ENG17_PREVIEW_ORIGIN.fullmatch(origin):
        return
    raise HTTPException(403, 'Origin không được phép.')


def cleanup_expired():
    with connect() as db, db.transaction():
        for table in DEMO_DATA:
            db.execute(f"DELETE FROM agentic_demo.{table} WHERE created_at < now() - interval '24 hours'")
        db.execute("DELETE FROM agentic_demo.demo_uploads WHERE day < (now() AT TIME ZONE 'UTC') - interval '24 hours'")


def cleanup_lazily():
    global _cleanup_after
    with _CLEANUP_LOCK:
        if time.monotonic() >= _cleanup_after:
            cleanup_expired()
            _cleanup_after = time.monotonic() + 3600


def clear_demo_session(session_id):
    with connect() as db, db.transaction():
        for table in DEMO_DATA:
            db.execute(f'DELETE FROM agentic_demo.{table} WHERE demo_session=%s', (session_id,))


def client_ip(request):
    # Vercel đặt header này tại edge; không tin X-Forwarded-For do khách tự gửi.
    raw = (request.headers.get('x-vercel-forwarded-for', '') if os.getenv('VERCEL') == '1'
           else (request.client.host if request.client else ''))
    try:
        address = ip_address(raw)
        if address.version == 6:  # Giới hạn IPv6 theo /64, tránh xoay địa chỉ trong cùng prefix.
            return f'v6:{int(address) >> 64:x}'
        return str(address)
    except ValueError:
        raise HTTPException(503, 'Không xác định được địa chỉ kết nối.') from None


def rate_limit(*buckets, seconds):
    now = int(time.time())
    start = now // seconds * seconds
    with connect() as db, db.transaction():
        accepted = []
        for bucket, maximum in sorted(buckets):
            key = _sign(f'quota:{bucket}')
            accepted.append(db.execute('''INSERT INTO agentic_demo.cloud_limits AS lim VALUES (%s, %s, 1)
                ON CONFLICT (bucket, window_start) DO UPDATE SET hits=lim.hits+1 WHERE lim.hits < %s
                RETURNING hits''', (key, start, maximum)).fetchone())
        if any(row is None for row in accepted):
            raise HTTPException(429, 'Đã hết lượt trong khoảng thời gian này.',
                                headers={'Retry-After': str(start + seconds - now)})
        if secrets.randbelow(64) == 0:
            db.execute('DELETE FROM agentic_demo.cloud_limits WHERE window_start < %s', (now - 86400,))
