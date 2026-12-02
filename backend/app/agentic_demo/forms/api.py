"""Chỉ gắn router vào server loopback; admin duyệt mẫu, luật sư duyệt hồ sơ."""
# ruff: noqa: B008
from functools import cache
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints

from ..api import ThreadId, _principal, _require, lawyer
from ..llm import _provider_settings, dahl_chat_model
from ..upload_request import MULTIPART_SCHEMA, read_upload
from .content import MAX_UPLOAD, UploadError
from .extract import preview_template
from .schema import Template, TemplateEdit, Values
from .workflow import Forms

router = APIRouter(prefix='/api/demo/forms', tags=['agentic-demo-forms'])
admin = _require('admin')
reader = _require('admin', 'lawyer')
DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
PRIVATE = {'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'}
FORMS_MODEL = 'zai-org/GLM-5.3-Flash'


def _model():
    config = _provider_settings()
    route = config.cloud_route()
    if not route or urlsplit(route.base_url).hostname != 'inference.dahl.global':
        raise RuntimeError('Forms cần cấu hình gateway DAHL.')
    model = dahl_chat_model(config, route, model=FORMS_MODEL, non_streaming=True)
    # GLM free trên DAHL hay 429 cho mọi key (Minh gặp "Chưa đề xuất được giá trị"): giữ dự phòng
    # key khác/model khác nhưng chỉ trong DAHL và không bao giờ DeepSeek.
    if hasattr(model, 'fallback_pairs'):
        model.fallback_pairs = [(m, k) for m, k in model.fallback_pairs if 'deepseek' not in m.lower()]
    return model.with_config({'run_name': 'forms-model'}).bind(max_tokens=4600)


@cache
def get_forms():
    return Forms(Path(__file__).resolve().parents[4] / 'data/forms', _model, remote=True)


class FillRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    template_id: ThreadId
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')

    values: Values
    approved: StrictBool


@router.post('/templates', response_model=Template, status_code=201, dependencies=[Depends(admin)],
             openapi_extra=MULTIPART_SCHEMA)
async def upload(request: Request, forms=Depends(get_forms)):
    data, _, _, name = await read_upload(request, MAX_UPLOAD, include_name=True)
    try:
        return await run_in_threadpool(forms.library.create, data, name, forms.model_factory)
    except UploadError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    except Exception:  # noqa: BLE001 - lỗi model/parser không gửi nội dung hoặc khóa ra ngoài.
        raise HTTPException(503, 'Chưa thể xử lý hoặc lưu mẫu. Hãy thử lại.') from None


@router.get('/templates', response_model=list[Template])
def templates(user=Depends(reader), forms=Depends(get_forms)):
    return forms.library.list(approved_only=user['role'] == 'lawyer')


@router.get('/templates/{ident}', response_model=Template)
def template(ident: ThreadId, user=Depends(reader), forms=Depends(get_forms)):
    try:
        return forms.library.get(ident, approved_only=user['role'] == 'lawyer')
    except LookupError:
        raise HTTPException(404, 'Không tìm thấy mẫu phù hợp.') from None


@router.get('/templates/{ident}/preview', dependencies=[Depends(admin)])
def template_preview(ident: ThreadId, forms=Depends(get_forms)):
    try:
        forms.library.get(ident)
        return {'preview_html': preview_template(forms.library.raw(ident))}
    except (LookupError, FileNotFoundError):
        raise HTTPException(404, 'Không tìm thấy mẫu.') from None


@router.put('/templates/{ident}', response_model=Template, dependencies=[Depends(admin)])
def edit_template(ident: ThreadId, edit: TemplateEdit, forms=Depends(get_forms)):
    try:
        with forms.lock:
            return forms.library.edit(ident, edit)
    except LookupError:
        raise HTTPException(404, 'Không tìm thấy mẫu.') from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.post('/fill')
def fill(body: FillRequest, user=Depends(lawyer), forms=Depends(get_forms)):
    try:
        return forms.start(body.template_id, body.description, _principal(user)[0])
    except LookupError:
        raise HTTPException(404, 'Không tìm thấy mẫu đã duyệt.') from None
    except Exception:  # noqa: BLE001 - không trả lỗi provider hoặc mô tả khách.
        raise HTTPException(503, 'DAHL (gói miễn phí) đang quá tải, chưa đề xuất được giá trị. '
                                 'Đợi vài giây rồi bấm lại; mô tả bạn nhập vẫn còn trên form.') from None


@router.post('/fill/{thread_id}')
def review(thread_id: ThreadId, body: ReviewRequest, user=Depends(lawyer), forms=Depends(get_forms)):
    try:
        return forms.resume(thread_id, body.values, body.approved, _principal(user)[0])
    except LookupError:
        raise HTTPException(404, 'Không tìm thấy phiên đang chờ bổ sung hoặc duyệt.') from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except Exception:  # noqa: BLE001 - tránh gửi dữ liệu hồ sơ từ lỗi nội bộ.
        raise HTTPException(503, 'Chưa xuất được Word.') from None


@router.get('/documents/{ident}.docx')
def document(ident: ThreadId, user=Depends(lawyer), forms=Depends(get_forms)):
    path = forms.library.document(ident, _principal(user)[0])
    if not path.is_file():
        raise HTTPException(404, 'Không tìm thấy tài liệu.')
    return FileResponse(path, filename=f'bieu-mau-{ident}.docx', media_type=DOCX, headers=PRIVATE)
