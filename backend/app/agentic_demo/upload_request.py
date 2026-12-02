"""Đọc multipart với giới hạn cả luồng để không spool đĩa không giới hạn."""
from fastapi import HTTPException, Request
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser


async def read_upload(request: Request, limit: int):
    content_type = request.headers.get('content-type', '')
    if content_type.partition(';')[0].strip().lower() != 'multipart/form-data':
        raise HTTPException(415, 'Cần tải lên bằng multipart/form-data.')
    full_limit = limit + 64 * 1024

    async def bounded_stream():
        seen = 0
        async for chunk in request.stream():
            seen += len(chunk)
            if seen > full_limit:
                raise HTTPException(413, 'Tệp vượt giới hạn kích thước.')
            yield chunk

    try:
        form = await MultiPartParser(request.headers, bounded_stream(), max_files=1,
                                     max_fields=1, max_part_size=64).parse()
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
        return await file.read(limit + 1), file.content_type, thread
    finally:
        await form.close()


MULTIPART_SCHEMA = {'requestBody': {'required': True, 'content': {'multipart/form-data': {'schema': {
    'type': 'object', 'required': ['file'], 'properties': {
        'file': {'type': 'string', 'format': 'binary'}, 'thread_id': {'type': 'string'},
    },
}}}}}
