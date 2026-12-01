"""Khởi động Langfuse v2 bằng image cục bộ, không in hoặc truyền khóa qua CLI."""
import argparse
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.agentic_demo.obs import KEYS, demo_client
from app.agentic_demo.prompts import publish_prompts


def docker(*args, env=None):
    return subprocess.run(["docker", *args], cwd=ROOT, env=env, capture_output=True, text=True,
                          check=True, timeout=120).stdout.strip()


def local_keys():
    KEYS.parent.mkdir(parents=True, exist_ok=True)
    public = "pk-lf-" + secrets.token_hex(16)
    secret = "sk-lf-" + secrets.token_hex(32)
    values = {
        "LANGFUSE_ENABLED": "true", "LANGFUSE_HOST": "http://localhost:3002",
        "LANGFUSE_PUBLIC_KEY": public, "LANGFUSE_SECRET_KEY": secret,
        "LANGFUSE_INIT_PROJECT_PUBLIC_KEY": public, "LANGFUSE_INIT_PROJECT_SECRET_KEY": secret,
        "LANGFUSE_INIT_ORG_ID": "lawvn-demo-org", "LANGFUSE_INIT_ORG_NAME": "LawVN Demo",
        "LANGFUSE_INIT_PROJECT_ID": "lawvn-demo", "LANGFUSE_INIT_PROJECT_NAME": "LawVN Demo",
        "LANGFUSE_INIT_USER_EMAIL": "demo@example.test", "LANGFUSE_INIT_USER_NAME": "LawVN Demo",
        "LANGFUSE_INIT_USER_PASSWORD": secrets.token_urlsafe(24),
        "NEXTAUTH_SECRET": secrets.token_urlsafe(32), "SALT": secrets.token_urlsafe(32),
    }
    try:
        with os.fdopen(os.open(KEYS, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as out:
            out.writelines(f"{name}={value}\n" for name, value in values.items())
    except FileExistsError:
        pass  # Không đổi khóa đã được đăng ký hoặc in lại giá trị.


def start(existing_db):
    os.environ["DEMO_LANGFUSE_LOCAL"] = "true"
    env = os.environ.copy()
    compose = ["compose", "--env-file", ".env.example", "-f", "docker-compose.yml"]
    args = ["up", "-d", "--pull", "never"]
    docker("image", "inspect", "langfuse/langfuse:2", "--format", "{{.Id}}")
    local_keys()
    if existing_db:
        host = docker("inspect", "--format", "{{(index .NetworkSettings.Networks \"bridge\").IPAddress}}", existing_db)
        if not host:
            raise RuntimeError("Container Postgres không có địa chỉ trên bridge mặc định.")
        docker("exec", existing_db, "sh", "-ec",
               'psql -U "$POSTGRES_USER" -d postgres -tAc "SELECT datname FROM pg_database" | '
               'grep -qx langfuse || createdb -U "$POSTGRES_USER" langfuse')
        # Chỉ chuyển thông tin kết nối trong tiến trình, không ra stdout/báo cáo/tệp compose.
        raw = docker("exec", existing_db, "sh", "-c", 'printf "%s\\n%s" "$POSTGRES_USER" "$POSTGRES_PASSWORD"')
        user, password = raw.split("\n", 1)
        env["DEMO_LANGFUSE_DB_URL"] = f"postgresql://{quote(user, safe='')}:{quote(password, safe='')}@{host}:5432/langfuse"
        override = ROOT / "data/demo/langfuse_bridge.json"
        override.write_text(json.dumps({"services": {"langfuse": {"network_mode": "bridge"}}}), encoding="utf-8")
        compose += ["-f", str(override.relative_to(ROOT))]
        args += ["--no-deps"]
    docker(*compose, "--profile", "obs", *args, "langfuse", env=env)
    for _ in range(45):
        try:
            with urlopen("http://localhost:3002/api/public/health", timeout=2) as health:
                if health.status == 200:
                    break
        except OSError:
            pass
        time.sleep(2)
    else:
        raise TimeoutError("Langfuse chưa healthy.")
    client = demo_client()
    if client is None or not client.auth_check():
        raise RuntimeError("Langfuse chưa xác thực khóa headless.")
    print("Langfuse: http://localhost:3002")
    print("Prompt versions:", publish_prompts(client))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--existing-db", help="Tên container Postgres đang chạy trên bridge mặc định")
    args = parser.parse_args()
    try:
        start(args.existing_db)
    except Exception as exc:  # noqa: BLE001 - không in lỗi có thể chứa thông tin kết nối.
        print(f"BLOCKED: khởi động Langfuse ({type(exc).__name__}); không in thông tin kết nối.", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
