"""Biểu mẫu F2: nhận DOCX/PDF có chữ, lưu và duyệt trên Neon, không OCR hay Office worker."""
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import Response
from psycopg.types.json import Jsonb
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.agentic_demo.forms.content import UploadError, _word, editable_tabs
from app.agentic_demo.forms.convert import Converted, _save, rebuild
from app.agentic_demo.forms.extract import preview_template, render, scan_upload
from app.agentic_demo.forms.schema import TemplateEdit, Values
from app.v55_cloud_auth import actor, require_origin
from app.v55_cloud_rag import connect

router = APIRouter(prefix='/api/forms')
MAX_BYTES = 2 * 1024**2
MIME = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def convert(raw, suffix):
    if suffix == '.docx':
        doc = editable_tabs(_word(raw))
        return Converted(_save(doc), 'docx', 'native')
    if suffix != '.pdf':
        raise UploadError('Bản online chỉ nhận DOCX hoặc PDF có chữ; không OCR ảnh/bản scan.')
    from pypdf import PdfReader

    try:
        pdf = PdfReader(BytesIO(raw), strict=True)
        if pdf.is_encrypted or not 1 <= len(pdf.pages) <= 10:
            raise UploadError('PDF phải có từ 1 đến 10 trang và không bị khóa.', 422)
        pages = [page.extract_text() or '' for page in pdf.pages]
    except UploadError:
        raise
    except Exception as exc:
        raise UploadError('Không đọc được PDF hợp lệ.', 422) from exc
    if not all(page.strip() for page in pages):
        raise UploadError('PDF có trang không có lớp chữ; OCR bản scan chỉ có ở bản local.', 422)
    if sum(map(len, pages)) > 80_000:
        raise UploadError('PDF có quá nhiều chữ.', 422)
    docx = rebuild([[{'text': line} for line in page.splitlines() if line.strip()] for page in pages])
    return Converted(docx, 'pdf', 'pdf-text', ('Dựng lại từ lớp chữ; bố cục có thể thay đổi.',))


def _save_template(raw, filename):
    try:
        converted = convert(raw, Path(filename).suffix.lower())
        word, edit, source, _, _ = scan_upload(converted, filename, None)
    except UploadError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    metadata = {**edit.model_dump(exclude={'approved'}), 'source_format': source,
                'warnings': list(converted.warnings)}
    tid = uuid4()
    with connect() as db:
        db.execute('INSERT INTO agentic_demo.cloud_templates (id, metadata, word) VALUES (%s,%s,%s)',
                   (tid, Jsonb(metadata), word))
    return {'id': tid, **metadata, 'approved': False}


@router.post('', status_code=201)
async def upload(request: Request, filename: str = Query(min_length=1, max_length=180)):
    require_origin(request)
    await run_in_threadpool(actor, request, 'admin')
    raw = bytearray()
    async for piece in request.stream():
        if len(raw) + len(piece) > MAX_BYTES:
            raise HTTPException(413, 'Tệp vượt quá 2 MiB.')
        raw.extend(piece)
    return await run_in_threadpool(_save_template, bytes(raw), filename)


@router.get('')
def templates(request: Request):
    user = actor(request, 'admin', 'lawyer')
    with connect() as db:
        rows = db.execute('''SELECT id, metadata, approved FROM agentic_demo.cloud_templates
            WHERE approved OR %s ORDER BY created_at DESC, id LIMIT 100''', (user['role'] == 'admin',))
        return [{'id': tid, **meta, 'approved': approved} for tid, meta, approved in rows]


def _get(db, tid, include_pending):
    row = db.execute('''SELECT metadata, word, approved FROM agentic_demo.cloud_templates
                       WHERE id=%s AND (approved OR %s)''', (tid, include_pending)).fetchone()
    if not row:
        raise HTTPException(404, 'Không tìm thấy mẫu.')
    return row


@router.get('/{tid}')
def detail(tid: UUID, request: Request):
    user = actor(request, 'admin', 'lawyer')
    with connect() as db:
        meta, word, approved = _get(db, tid, user['role'] == 'admin')
    return {**meta, 'id': tid, 'approved': approved, 'preview': preview_template(word)}


@router.post('/{tid}/approve')
def approve(tid: UUID, request: Request):
    require_origin(request)
    actor(request, 'admin')
    with connect() as db:
        if not db.execute('UPDATE agentic_demo.cloud_templates SET approved=true WHERE id=%s RETURNING id',
                          (tid,)).fetchone():
            raise HTTPException(404, 'Không tìm thấy mẫu.')
    return {'approved': True}


class Fill(BaseModel):
    values: Values


@router.post('/{tid}/fill')
def fill(tid: UUID, data: Fill, request: Request):
    require_origin(request)
    actor(request, 'lawyer')
    with connect() as db:
        meta, word, _ = _get(db, tid, False)
    schema = TemplateEdit(title=meta['title'], fields=meta['fields'], approved=True)
    if set(data.values) - {f.name for f in schema.fields}:
        raise HTTPException(422, 'Tên trường không khớp mẫu.')
    values = {}
    for field in schema.fields:
        value = data.values.get(field.name)
        if field.type == 'checkbox' and (isinstance(value, bool) or value is None):
            value = '☑' if value else '☐'
        elif field.type != 'checkbox' and (value is None or isinstance(value, str)):
            value = value or ''
        else:
            raise HTTPException(422, 'Sai kiểu dữ liệu của trường.')
        values[field.id] = value
    try:
        result, _ = render(word, values)
    except ValueError:
        raise HTTPException(422, 'Giá trị chứa ký tự hoặc mã giữ chỗ không hợp lệ.') from None
    return Response(result, media_type=MIME, headers={'Content-Disposition': 'attachment; filename="mau-da-dien.docx"'})
