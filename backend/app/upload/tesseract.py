"""Giữ engine OCR mặc định cho các luồng upload không dùng Voice V1."""
import subprocess
import tempfile
from pathlib import Path
from unicodedata import normalize

from PIL import Image


def ocr_image(img: Image.Image) -> tuple[str, float | None]:
    """OCR một ảnh PIL bằng tesseract; trả (chữ, conf 0..1)."""
    gray = img.convert('L')
    if gray.width < 1500:
        gray = gray.resize((gray.width * 2, gray.height * 2), Image.LANCZOS)
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / 'page.png'
        gray.save(png, format='PNG')
        try:
            proc = subprocess.run(
                ['tesseract', str(png), 'stdout', '-l', 'vie+eng', '--psm', '3', 'tsv'],
                capture_output=True, text=True, timeout=120, check=False,
            )
        except FileNotFoundError as exc:
            raise RuntimeError('không tìm thấy tesseract') from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('tesseract chạy quá 120 giây') from exc
    if proc.returncode != 0:
        raise RuntimeError(f'tesseract lỗi: {proc.stderr.strip()[:200]}')
    return _parse_tsv(proc.stdout)


def _parse_tsv(tsv: str) -> tuple[str, float | None]:
    lines: list[str] = []
    words: list[str] = []
    confs: list[float] = []
    line_key = par_key = None
    for row in tsv.splitlines()[1:]:
        cols = row.split('\t')
        if len(cols) < 12 or cols[0] != '5':
            continue
        word = cols[11].strip()
        if not word:
            continue
        par, key = (cols[2], cols[3]), (cols[2], cols[3], cols[4])
        if line_key is not None and key != line_key:
            lines.append(' '.join(words))
            words = []
            if par != par_key:
                lines.append('')
        line_key, par_key = key, par
        words.append(word)
        conf = float(cols[10])
        if conf >= 0:
            confs.append(conf)
    if words:
        lines.append(' '.join(words))
    text = normalize('NFC', '\n'.join(lines)).strip()
    conf = round(sum(confs) / len(confs) / 100, 4) if confs else None
    return text, conf
