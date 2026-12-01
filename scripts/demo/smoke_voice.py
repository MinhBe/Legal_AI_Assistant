"""Chạy API thật với dữ liệu mẫu có trong worktree; chỉ in kết quả đã qua guard."""
import argparse
import io
import textwrap
from time import perf_counter

import httpx
from build_corpus import DEMO, ROOT, jsonl
from PIL import Image, ImageDraw, ImageFont

URL = 'http://127.0.0.1:9000'


def image():
    row = next(row for row in jsonl(DEMO / 'corpus/chunks.jsonl')
               if 'Nhóm công việc còn lại: trần sáu ngày làm việc' in row['text'])
    excerpt = row['text'] + '\nThời gian thử việc tối đa với nhóm công việc còn lại là bao lâu?'
    lines = '\n'.join(line for part in excerpt.splitlines() for line in textwrap.wrap(part, width=58))
    font = ImageFont.truetype('arial.ttf', 34)
    img = Image.new('RGB', (1200, 350), 'white')
    ImageDraw.Draw(img).multiline_text((25, 25), lines, fill='black', font=font, spacing=10)
    out = io.BytesIO()
    img.save(out, 'PNG')
    return out.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind', choices=('audio', 'file', 'en'))
    kind = parser.parse_args().kind
    headers = {'X-Demo-Role': 'developer'}
    with httpx.Client(base_url=URL, headers=headers, timeout=240) as client:
        start = perf_counter()
        url = '/api/demo/chat'
        if kind == 'audio':
            sample = ROOT / 'frontend/public/demo/ghi-am-mau.wav'
            response = client.post(url + '/audio', files={'file': (sample.name, sample.read_bytes(), 'audio/wav')})
        elif kind == 'file':
            response = client.post(url + '/file', files={'file': ('viet.png', image(), 'image/png')})
        else:
            response = client.post(url, json={'question': 'How long can a probation period last under Vietnamese labour law?'})
        row = response.json()
        elapsed = round(perf_counter() - start, 2)
        print('HTTP', response.status_code, 'elapsed_s', elapsed)
        if not response.is_success:
            print(row.get('detail'))
            return
        keys = ('status', 'source', 'language', 'guard', 'citations', 'trace_id')
        print({key: row[key] for key in keys})
        if kind == 'en':
            print('Answer:', row['answer'])
        trace = client.get(f"/api/demo/trace/{row['trace_id']}").json()
        print('Spans:', [(span['node'], span['elapsed_ms']) for span in trace['spans']])


if __name__ == '__main__':
    main()
