"""Đọc multipart với giới hạn cả luồng để không spool đĩa không giới hạn."""
from fastapi import HTTPException, Request
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser


class _TooLarge(MultiPartException):
    pass


async def read_upload(request: Request, limit: int, *, include_name=False, include_question=False,
                      include_model=False):
    content_type = request.headers.get('content-type', '')
    if content_type.partition(';')[0].strip().lower() != 'multipart/form-data':
        raise HTTPException(415, 'Cần tải lên bằng multipart/form-data.')
    full_limit = limit + 64 * 1024

    async def bounded_stream():
        seen = 0
        async for chunk in request.stream():
            seen += len(chunk)
            if seen > full_limit:
                raise _TooLarge('Tệp vượt giới hạn kích thước.')
            yield chunk

    try:
        form = await MultiPartParser(request.headers, bounded_stream(), max_files=1,
                                     max_fields=1 + int(include_model),
                                     max_part_size=12000 if include_question else 64).parse()
    except _TooLarge as exc:
        raise HTTPException(413, str(exc)) from None
    except MultiPartException:
        raise HTTPException(400, 'Multipart không hợp lệ.') from None
    try:
        file, thread = form.get('file'), form.get('thread_id')
        if not isinstance(file, UploadFile):
            raise HTTPException(422, 'Thiếu trường file.')
        if thread is not None:
            import re

            if not isinstance(thread, str) or not re.fullmatch(r'[0-9a-f]{32}', thread):
                raise HTTPException(422, 'thread_id không hợp lệ.')
        if (file.size or 0) > limit:
            raise HTTPException(413, 'Tệp vượt giới hạn kích thước.')
        result = await file.read(limit + 1), file.content_type, thread
        if include_question:
            question = form.get('question', '')
            if not isinstance(question, str) or len(question) > 3000:
                raise HTTPException(422, 'Câu hỏi không hợp lệ.')
            result = (*result, question.strip())
        elif include_name:
            result = (*result, file.filename or '')
        if include_model:
            model = form.get('model')
            if model is not None and (not isinstance(model, str) or len(model) > 32):
                raise HTTPException(422, 'Model không hợp lệ.')
            return (*result, model)
        return result
    finally:
        await form.close()


MULTIPART_SCHEMA = {'requestBody': {'required': True, 'content': {'multipart/form-data': {'schema': {
    'type': 'object', 'required': ['file'], 'properties': {
        'file': {'type': 'string', 'format': 'binary'}, 'thread_id': {'type': 'string'},
    },
}}}}}
