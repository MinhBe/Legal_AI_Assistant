"""Xác thực định dạng từ byte; không tin tên tệp hoặc MIME khách khai."""
from __future__ import annotations

import io
from zipfile import BadZipFile, ZipFile

from PIL import Image, UnidentifiedImageError

AUDIO_LIMIT = 15 * 1024 * 1024
FILE_LIMIT = 10 * 1024 * 1024
MAX_PIXELS = 12_000_000
DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


class MediaTypeError(ValueError):
    """Định dạng không hỗ trợ hoặc sai MIME."""


class AudioInputError(ValueError):
    """Âm thanh không giải mã được hoặc quá dài."""


def _check_claim(claimed, actual):
    if claimed and claimed.split(';', 1)[0].strip().lower() not in {'application/octet-stream', *actual}:
        raise MediaTypeError('MIME khai báo không khớp nội dung tệp.')


def audio_type(data: bytes, claimed: str) -> tuple[str, str]:
    if data.startswith(b'RIFF') and data[8:12] == b'WAVE':
        kind, mime, aliases = 'wav', 'audio/wav', ('audio/x-wav', 'audio/wave')
    elif data.startswith(b'\x1a\x45\xdf\xa3') and b'webm' in data[:64]:
        kind, mime, aliases = 'matroska', 'audio/webm', ('video/webm',)
    elif data.startswith(b'OggS'):
        kind, mime, aliases = 'ogg', 'audio/ogg', ('application/ogg',)
    elif data.startswith(b'fLaC'):
        kind, mime, aliases = 'flac', 'audio/flac', ('audio/x-flac',)
    elif data[4:8] == b'ftyp':
        kind, mime, aliases = 'mov', 'audio/mp4', ('audio/x-m4a', 'video/mp4')
    elif data.startswith(b'ID3') or (len(data) >= 2 and data[0] == 255 and data[1] & 0xe0 == 0xe0 and data[1] & 0x06):
        kind, mime, aliases = 'mp3', 'audio/mpeg', ('audio/mp3',)
    else:
        raise MediaTypeError('Chỉ hỗ trợ âm thanh WAV, WebM, OGG, FLAC, M4A hoặc MP3.')
    _check_claim(claimed, (mime, *aliases))
    return kind, mime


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
