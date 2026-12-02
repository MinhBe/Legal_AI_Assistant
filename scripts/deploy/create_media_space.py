"""Tạo HF Space `minhbe/lawvn-media` (PhoWhisper ASR + VietOCR) từ deploy/hf-space-media.

Chạy bởi Minh (đã `hf auth login`):  .venv\\Scripts\\python.exe scripts\\deploy\\create_media_space.py
- Mở công khai repo model PhoWhisper ct2 (bản chuyển đổi của vinai/PhoWhisper-small, BSD-3) để Space
  tải không cần token.
- Space công khai nhưng mọi API cần `Authorization: Bearer <MEDIA_API_KEY>`; khoá sinh ngẫu nhiên,
  lưu ở data/demo/media/media_api.key (gitignore) và đặt làm secret của Space. Không in khoá.
"""
import secrets
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parents[2]
KEY_FILE = ROOT / "data/demo/media/media_api.key"
SPACE = "minhbe/lawvn-media"
MODEL = "minhbe/phowhisper-small-ct2"


def main() -> None:
    api = HfApi()
    KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
    if not KEY_FILE.exists():
        KEY_FILE.write_text(secrets.token_hex(32), encoding="utf-8")
    key = KEY_FILE.read_text(encoding="utf-8").strip()
    api.update_repo_settings(MODEL, private=False)
    api.create_repo(SPACE, repo_type="space", space_sdk="docker", private=False, exist_ok=True)
    api.add_space_variable(SPACE, "ASR_MODEL_REPO", MODEL)
    api.add_space_secret(SPACE, "MEDIA_API_KEY", key)
    api.upload_folder(folder_path=str(ROOT / "deploy/hf-space-media"), repo_id=SPACE, repo_type="space",
                      ignore_patterns=["test_app.py", "bench_local.py", "__pycache__/*"])
    print("Space:", f"https://huggingface.co/spaces/{SPACE}", "| stage:", api.get_space_runtime(SPACE).stage)
    print("API:", "https://minhbe-lawvn-media.hf.space  (khoá trong", KEY_FILE.relative_to(ROOT), ")")


if __name__ == "__main__":
    main()
