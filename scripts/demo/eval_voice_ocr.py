"""CER trên 10 ảnh PIL từ corpus staging, không tải ảnh bên ngoài."""
import io
import json
import sys
import textwrap
from time import perf_counter
from unicodedata import normalize

from build_corpus import DEMO, ROOT, jsonl
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, str(ROOT / 'backend'))
from app.agentic_demo.ocr import read_document  # noqa: E402


def canonical(text):
    return ' '.join(normalize('NFC', text).split())


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        next_row = [i]
        for j, y in enumerate(b, 1):
            next_row.append(min(row[j] + 1, next_row[-1] + 1, row[j - 1] + (x != y)))
        row = next_row
    return row[-1]


def fixtures():
    corpus = list(jsonl(DEMO / 'corpus/chunks.jsonl'))
    for n in range(10):
        row = corpus[n * 197 + 17]
        lines = '\n'.join(textwrap.wrap(canonical(row['text']), width=49)[:3])
        size = 24 if n % 2 == 0 else 34
        font = ImageFont.truetype('arial.ttf', size)
        img = Image.new('RGB', (1000, 190), 'white')
        ImageDraw.Draw(img).multiline_text((35, 25), lines, fill='black', font=font, spacing=12)
        if n == 9:
            img = img.rotate(3, resample=Image.Resampling.BICUBIC, fillcolor='white')
            img = img.filter(ImageFilter.GaussianBlur(0.8))
        out = io.BytesIO()
        img.save(out, 'PNG')
        yield n + 1, size, canonical(lines), out.getvalue()


def main():
    errors = length = 0
    for n, size, expected, data in fixtures():
        start = perf_counter()
        text, meta = read_document(data, 'image/png')
        count = distance(expected, canonical(text))
        length += len(expected)
        errors += count
        print(json.dumps(dict(image=n, font_px=size, errors=count, chars=len(expected), cer=count / len(expected),
                              seconds=round(perf_counter() - start, 2), model=meta['model'])), flush=True)
    print(json.dumps(dict(errors=errors, chars=length, micro_cer=errors / length)))


if __name__ == '__main__':
    main()
