"""Chuẩn hóa tệp thành Word chỉnh sửa được trước khi dò vị trí F2."""
import re
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

from .content import MAX_UPLOAD, UploadError, _word, editable_tabs

MAX_PAGES = 10
MAX_PIXELS = 25_000_000
IMAGES = {'.png': 'png', '.jpg': 'jpeg', '.jpeg': 'jpeg', '.tif': 'tiff', '.tiff': 'tiff', '.webp': 'webp'}
DOTS = re.compile(r'[.…·](?:[ \t\u00a0]*[.…·]){2,}')
UNSAFE_XML = re.compile(r'[^\x09\x0a\x0d\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]')
OCR_WARNING = 'OCR có thể sai chữ, dấu tiếng Việt hoặc chỗ trống; admin cần kiểm kỹ trước khi duyệt.'


@dataclass(frozen=True)
class Converted:
    word: bytes
    source_format: str
    engine: str
    warnings: tuple[str, ...] = ()


def _save(doc):
    output = BytesIO()
    doc.save(output)
    return output.getvalue()


def _clean(text):
    return DOTS.sub('……', UNSAFE_XML.sub('', text))


def _text_blocks(text):
    return [{'text': line} for line in text.splitlines() if line.strip()]


def rebuild(pages):
    doc = Document()
    font = doc.styles['Normal'].font
    font.name, font.size = 'Times New Roman', Pt(13)
    for i, blocks in enumerate(pages):
        if i:
            doc.add_page_break()
        for block in blocks:
            if 'text' in block:
                doc.add_paragraph(_clean(block['text']))
            else:
                rows = block['table']
                table = doc.add_table(rows=len(rows), cols=max(map(len, rows)), style='Table Grid')
                for row, values in zip(table.rows, rows, strict=True):
                    for cell, text in zip(row.cells, values, strict=False):
                        cell.text = _clean(text)
    return _save(doc)


def _flatten_boxes(doc):
    body = doc.element.body
    for box in reversed(list(body.iter(qn('w:txbxContent')))):
        anchor = next(box.iterancestors(qn('w:p')), None)
        if anchor is None:
            continue
        for child in reversed(list(box)):
            if child.tag in (qn('w:p'), qn('w:tbl')):
                anchor.addnext(child)
        shape = next((node for node in box.iterancestors() if node.tag in (qn('w:drawing'), qn('w:pict'))), box)
        shape.getparent().remove(shape)
    for prop in list(body.iter(qn('w:framePr'))):
        prop.getparent().remove(prop)


def _editable_dots(doc):
    # Gộp hàng chấm rời hoặc pha nhiều loại dấu, giữ kiểu của dấu đầu tiên.
    for para in doc.element.body.iter(qn('w:p')):
        nodes = list(para.xpath('./w:r/w:t | ./w:r/w:tab | ./w:r/w:br'))
        for group in _text_groups(nodes):
            offset, spans = 0, []
            for node in group:
                text = node.text or ''
                spans.append((offset, offset + len(text), node))
                offset += len(text)
            for match in reversed(list(DOTS.finditer(''.join(node.text or '' for node in group)))):
                start, end = match.span()
                for left, right, node in spans:
                    if left < right and left < end and start < right:
                        text = node.text or ''
                        node.text = text[:max(0, start - left)] + ('……' if left <= start else '') + text[end-left:]
                        node.set(qn('xml:space'), 'preserve')


def _text_groups(nodes):
    group = []
    for node in nodes:
        if node.tag == qn('w:t'):
            group.append(node)
        elif group:
            yield group
            group = []
    if group:
        yield group


def _layout_pdf(raw):
    from pdf2docx import Converter

    output = BytesIO()
    converter = Converter(stream=raw)
    try:
        converter.convert(output, multi_processing=False, ignore_page_error=False)
    finally:
        converter.close()
    doc = _word(output.getvalue())
    _flatten_boxes(doc)
    _editable_dots(doc)
    if not any((node.text or '').strip() for node in doc.element.body.iter(qn('w:t'))):
        raise ValueError('Không có chữ trong Word chuyển đổi.')
    return _save(doc)


def _pdf(raw):
    from . import ocr

    try:
        import pymupdf
    except ImportError as exc:
        raise UploadError('Môi trường thiếu PyMuPDF để đọc PDF.', 503) from exc
    try:
        with pymupdf.open(stream=raw, filetype='pdf') as pdf:
            if pdf.needs_pass or not pdf.is_pdf:
                raise UploadError('PDF không hợp lệ hoặc bị khóa.')
            if not 1 <= len(pdf) <= MAX_PAGES:
                raise UploadError('PDF mẫu phải có từ 1 đến 10 trang.', 422)
            texts = [page.get_text(sort=True) for page in pdf]
            if sum(map(len, texts)) > 80_000:
                raise UploadError('PDF mẫu có quá nhiều chữ.', 422)
            if all(text.strip() for text in texts):
                try:
                    return Converted(_layout_pdf(raw), 'pdf', 'pdf2docx')
                except Exception:  # noqa: BLE001 - vẫn dùng lớp chữ khi bộ dựng bố cục lỗi.
                    return Converted(rebuild(map(_text_blocks, texts)), 'pdf', 'pdf-text',
                                     ('Không giữ được bố cục PDF; Word được dựng lại từ lớp chữ.',))
            pages, engines = [], []
            for page, text in zip(pdf, texts, strict=True):
                if text.strip():
                    pages.append(_text_blocks(text))
                elif not page.get_contents() and not page.get_images():
                    pages.append([])
                else:
                    scale = 200 / 72
                    _check_pixels(page.rect.width * scale, page.rect.height * scale)
                    png = page.get_pixmap(dpi=200, colorspace=pymupdf.csRGB, alpha=False).tobytes('png')
                    blocks, engine = ocr.recognize(png)
                    pages.append(blocks)
                    engines.append(engine)
            if not any(pages):
                raise UploadError('PDF không có chữ để chuyển thành Word.', 422)
            if any(text.strip() for text in texts):
                engines.insert(0, 'pdf-text')
            warning = (OCR_WARNING,) if any(engine != 'pdf-text' for engine in engines) else ()
            if 'pdf-text' in engines:
                warning += ('Lớp chữ được dựng lại, không giữ nguyên bố cục PDF.',)
            return Converted(rebuild(pages), 'pdf', '+'.join(dict.fromkeys(engines)), warning)
    except (RuntimeError, ValueError) as exc:
        if isinstance(exc, UploadError):
            raise
        raise UploadError('PDF không hợp lệ hoặc bị khóa.') from exc


def _check_pixels(width, height):
    if width < 1 or height < 1 or width * height > MAX_PIXELS:
        raise UploadError('Trang ảnh vượt giới hạn 25 triệu điểm ảnh hoặc không có kích thước hợp lệ.', 422)


def _image(raw, kind):
    from PIL import Image, ImageOps

    from . import ocr

    try:
        with Image.open(BytesIO(raw)) as image:
            if image.format.lower() != kind:
                raise UploadError('Nội dung ảnh không khớp phần mở rộng.')
            frames = getattr(image, 'n_frames', 1)
            if not 1 <= frames <= MAX_PAGES:
                raise UploadError('Tệp ảnh mẫu phải có từ 1 đến 10 khung.', 422)
            for index in range(frames):
                image.seek(index)
                _check_pixels(*image.size)
            pages, engines = [], []
            for index in range(frames):
                image.seek(index)
                oriented = ImageOps.exif_transpose(image).convert('RGBA')
                rgb = Image.new('RGB', oriented.size, 'white')
                rgb.paste(oriented, mask=oriented.getchannel('A'))
                buffer = BytesIO()
                rgb.save(buffer, format='PNG')
                blocks, engine = ocr.recognize(buffer.getvalue())
                pages.append(blocks)
                engines.append(engine)
    except Image.DecompressionBombError as exc:
        raise UploadError('Ảnh vượt giới hạn điểm ảnh.', 422) from exc
    except (OSError, EOFError, SyntaxError) as exc:
        raise UploadError('Không mở được tệp ảnh hợp lệ.') from exc
    if not any(pages):
        raise UploadError('OCR không tìm thấy chữ trong ảnh.', 422)
    return Converted(rebuild(pages), kind, '+'.join(dict.fromkeys(engines)), (OCR_WARNING,))


def _image_signature(kind, raw):
    if kind == 'webp':
        return raw[:4] == b'RIFF' and raw[8:12] == b'WEBP'
    return raw.startswith({'png': b'\x89PNG\r\n\x1a\n', 'jpeg': b'\xff\xd8\xff',
                           'tiff': (b'II*\x00', b'MM\x00*', b'II+\x00', b'MM\x00+')}[kind])


def normalize(raw, filename):
    if len(raw) > MAX_UPLOAD:
        raise UploadError('Tệp vượt giới hạn 10 MiB.', 413)
    suffix = Path(filename).suffix.lower()
    if suffix == '.docx' and raw.startswith(b'PK\x03\x04'):
        doc = editable_tabs(_word(raw))
        _editable_dots(doc)
        return Converted(_save(doc), 'docx', 'native')
    if suffix == '.pdf' and raw.startswith(b'%PDF-'):
        return _pdf(raw)
    if suffix == '.doc' and raw.startswith(bytes.fromhex('D0CF11E0A1B11AE1')):
        from .legacy import convert_doc

        return convert_doc(raw)
    if suffix in IMAGES and _image_signature(IMAGES[suffix], raw):
        return _image(raw, IMAGES[suffix])
    raise UploadError('Nội dung không khớp định dạng hỗ trợ: DOCX, DOC, PDF, PNG, JPEG, TIFF hoặc WebP.')
