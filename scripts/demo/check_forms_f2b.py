"""Kiểm mẫu thật qua DAHL, không mở server hoặc ghi đè thư viện demo."""
import argparse
import json
import os
import sys
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep
from traceback import extract_tb
from uuid import uuid4
from zipfile import ZipFile

import pymupdf
from docx import Document
from langchain_core.messages import AIMessage

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'backend'))

from app.agentic_demo.forms.api import _model
from app.agentic_demo.forms.content import UploadError
from app.agentic_demo.forms.ocr import (
    _dahl_client,
    _has_vision,
    rapid_blocks,
    vision_blocks,
)
from app.agentic_demo.forms.schema import TemplateEdit
from app.agentic_demo.forms.workflow import Forms


class FakeModel:
    def invoke(self, messages):
        payload = json.loads(messages[1].content)
        if isinstance(payload, list):
            output = [{'id': slot['id'], 'name': slot['id'], 'label': (slot['left'] or slot['right']).strip() or slot['id'],
                       'type': 'text', 'required': True} for slot in payload]
        else:
            output = {}
        return AIMessage(content=json.dumps(output, ensure_ascii=False))


def probe_ocr(image, summary):
    summary['rapidocr'] = rapid_blocks(image)
    try:
        client = _dahl_client()
        models = list(client.models.list()) if client else []
        vision = [model.id for model in models if _has_vision(model)]
        summary['dahl_catalog'] = {'total': len(models), 'vision': vision}
        if vision:
            summary['dahl_vision'] = vision_blocks(image, client, vision[0])
    except Exception as exc:  # noqa: BLE001 - không ghi lỗi chứa cấu hình hoặc dữ liệu thô.
        summary['dahl_catalog_error'] = type(exc).__name__


def value_for(field):
    return {'date': '2026-12-01', 'number': '12', 'checkbox': True,
            'choice': field.choices[0] if field.choices else None}.get(field.type, 'Nội dung giả để kiểm tra')


def fill_pdf(service, row, result):
    edit = TemplateEdit(title=row.title, approved=True, fields=row.fields)
    approved = service.library.edit(row.id, edit)
    scope = 'f2b-verification'
    pending = service.start(approved.id, 'Tôi tên Nguyễn Văn A, làm tại Phòng Kế toán, công ty Minh Họa.', scope)
    values = {field.name: pending['values'].get(field.name, value_for(field)) for field in approved.fields}
    done = service.resume(pending['thread_id'], values, True, scope)
    assert done['status'] == 'ok'
    path = service.library.document(done['document_id'], scope)
    doc = Document(path)
    with ZipFile(path) as zip_:
        assert all(b'{{F2_' not in zip_.read(item) for item in zip_.namelist() if item.endswith('.xml'))
    result['filled'] = {'path': path.relative_to(ROOT).as_posix(), 'paragraphs': len(doc.paragraphs),
                        'tables': len(doc.tables), 'bytes': path.stat().st_size, 'version': done['template_version'],
                        'sha256': sha256(path.read_bytes()).hexdigest(), 'proposed': sorted(pending['values']),
                        'before_review_missing': pending['missing'], 'internal_placeholder_count': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pause', type=float, default=0, help='Nghỉ giữa các mẫu thử DAHL (giây).')
    parser.add_argument('--offline-model', action='store_true', help='Dùng LLM giả, RapidOCR thật, không gọi mạng.')
    args = parser.parse_args()
    os.environ['CLOUD_LLM_MODEL'] = 'zai-org/GLM-5.3-Flash'
    if args.offline_model:
        os.environ['DEMO_FORMS_OCR'] = 'rapidocr'
    samples = ROOT / 'data/form-samples'
    base = samples / 'mau-don-xin-nghi-viec-so-1'
    output = ROOT / 'data/forms/f2b-check' / uuid4().hex[:8]
    output.mkdir(parents=True)
    png = output / (base.name + '-page-1-200dpi.png')
    with pymupdf.open(base.with_suffix('.pdf')) as pdf:
        png.write_bytes(pdf[0].get_pixmap(dpi=200, alpha=False).tobytes('png'))
    summary = {'model': 'fake' if args.offline_model else os.environ['CLOUD_LLM_MODEL'], 'ocr': {}, 'sources': {}}
    service = Forms(output, FakeModel if args.offline_model else _model)
    if args.offline_model:
        summary['ocr']['rapidocr'] = rapid_blocks(png.read_bytes())
    else:
        probe_ocr(png.read_bytes(), summary['ocr'])
    paths = (base.with_suffix('.docx'), base.with_suffix('.pdf'), png,
             next(samples.glob('van_thumau-don-xin-nghi-phep-*.doc')))
    for index, path in enumerate(paths):
        if index and args.pause > 0:
            sleep(args.pause)
        start = monotonic()
        record = summary['sources'][path.suffix] = {}
        try:
            row = service.library.create(path.read_bytes(), path.name, service.model_factory)
            record.update(engine=row.conversion.engine, warnings=row.conversion.warnings,
                          fields=[f.model_dump() for f in row.fields])
            if path.suffix == '.pdf':
                if args.pause > 0:
                    sleep(args.pause)
                fill_pdf(service, row, record)
        except Exception as exc:  # noqa: BLE001 - không lộ phản hồi gateway hay thông tin truy cập.
            record['error'] = str(exc) if isinstance(exc, UploadError) else type(exc).__name__
            frame = extract_tb(exc.__traceback__)[-1]
            record['where'] = f'{Path(frame.filename).name}:{frame.lineno} ({frame.name})'
            if getattr(exc, 'status_code', None) is not None:
                record['http_status'] = exc.status_code
        record['seconds'] = round(monotonic() - start, 2)
        print(path.suffix, record.get('engine'), len(record.get('fields', [])), record.get('error'), record['seconds'],
              flush=True)
    report = output / 'evidence.json'
    report.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(report.relative_to(ROOT))
    return int(any('error' in row for row in summary['sources'].values()))


if __name__ == '__main__':
    raise SystemExit(main())
