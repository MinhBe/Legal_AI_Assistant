"""Kiểm mọi dẫn chứng `file:dòng` trong một file Markdown (harness pi.dev, 23/11/2026).

    python -X utf8 tools/check-citations.py <file.md> [--repo <thư mục repo>]

Rút từ vòng thử UI-DISC-001: model miễn phí hay ghi đường dẫn không tồn tại hoặc số dòng vượt cuối file;
Dev tự viết một script kiểm như vậy ở lượt 3 và nhờ đó mới sạch. Công cụ này chạy được trước khi nộp
và trong oracle của Reviewer.

Nhận các dạng: `path/to/file.ts:12`, `file.ts:12-30`, `file.ts:12–30`, `file.ts:535,547`.
Đường dẫn tương đối tính từ --repo (mặc định: thư mục hiện tại). Thoát 0 nếu sạch, 1 nếu có lỗi.
"""

from __future__ import annotations

import argparse
import re
import sys
sys.stdout.reconfigure(encoding="utf-8")
from pathlib import Path

CITE = re.compile(r"`?((?:[\w.@-]+/)*[\w.@-]+\.[A-Za-z0-9]{1,6}):(\d+(?:\s*[-–]\s*\d+)?(?:\s*,\s*\d+(?:\s*[-–]\s*\d+)?)*)`?")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--repo", default=".")
    a = ap.parse_args()
    repo = Path(a.repo)
    text = Path(a.file).read_text(encoding="utf-8")
    sizes: dict[str, int | None] = {}
    bad, total = [], 0
    for ln, line in enumerate(text.splitlines(), 1):
        for m in CITE.finditer(line):
            path, spec = m.group(1), m.group(2)
            if path.startswith(("http", "www.")):
                continue
            total += 1
            if path not in sizes:
                f = repo / path
                sizes[path] = len(f.read_text(encoding="utf-8", errors="replace").splitlines()) if f.is_file() else None
            n = sizes[path]
            if n is None:
                bad.append(f"{a.file}:{ln}: không có file `{path}`")
                continue
            for part in re.split(r"\s*,\s*", spec):
                nums = [int(x) for x in re.split(r"\s*[-–]\s*", part)]
                if any(x < 1 or x > n for x in nums) or (len(nums) == 2 and nums[0] > nums[1]):
                    bad.append(f"{a.file}:{ln}: `{path}:{part}` ngoài phạm vi (file có {n} dòng)")
    print(f"{total} dẫn chứng, {len(bad)} lỗi")
    for b in bad:
        print("  " + b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
