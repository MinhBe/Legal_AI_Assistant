"""Xác thực định dạng từ byte; không tin tên tệp hoặc MIME khách khai."""
from __future__ import annotations

import io
from zipfile import BadZipFile, ZipFile

from lawvn_voice._audio import (
    AUDIO_LIMIT as AUDIO_LIMIT,
    AudioInputError as AudioInputError,
    MediaTypeError as MediaTypeError,
    _check_claim,
    audio_type as audio_type,
)
from PIL import Image, UnidentifiedImageError
FILE_LIMIT = 10 * 1024 * 1024
MAX_PIXELS = 12_000_000
DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def document_type(data: bytes, claimed: str) -> tuple[str, str]:
    from app.upload.extract import TooLarge

    if data.startswith(b'%PDF-'):
        suffix, mime = '.pdf', 'application/pdf'
    elif data.startswith(b'PK\x03\x04'):
        try:
            with ZipFile(io.BytesIO(data)) as package:
                entries = package.infolist()
                if len(entries) > 1000 or sum(row.file_size for row in entries) > 32 * 1024 * 1024:
                    raise TooLarge('DOCX giải nén quá lớn.')
                names = {row.filename.replace('\\', '/') for row in entries}
                if not {'[Content_Types].xml', 'word/document.xml'} <= names:
                    raise MediaTypeError('Tệp ZIP không phải DOCX.')
        except BadZipFile:
            raise MediaTypeError('DOCX không hợp lệ.') from None
        suffix, mime = '.docx', DOCX
    else:
        mapping = {'PNG': ('.png', 'image/png'), 'JPEG': ('.jpg', 'image/jpeg'),
                   'WEBP': ('.webp', 'image/webp'), 'TIFF': ('.tiff', 'image/tiff'), 'BMP': ('.bmp', 'image/bmp')}
        try:
            with Image.open(io.BytesIO(data), formats=list(mapping)) as image:
                if image.width * image.height > MAX_PIXELS:
                    raise TooLarge('Ảnh vượt giới hạn số điểm ảnh.')
                suffix, mime = mapping[image.format]
                image.verify()
        except TooLarge:
            raise
        except Image.DecompressionBombError:
            raise TooLarge('Ảnh vượt giới hạn số điểm ảnh.') from None
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
            raise MediaTypeError('Chỉ hỗ trợ ảnh, PDF hoặc DOCX hợp lệ.') from None
    _check_claim(claimed, (mime,))
    return suffix, mime
