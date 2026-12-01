"""PDF thật, không dùng OCR/model thật trong pytest."""
import ctypes
import io

import pytest
from app.agentic_demo import ocr
from PIL import Image

TEXT = 'How long can a probation period last under Vietnamese labour law?'
MIME = 'application/pdf'


def text_pdf():
    import pypdfium2 as pdf
    import pypdfium2.raw as raw

    out = io.BytesIO()
    with pdf.PdfDocument.new() as doc:
        page = doc.new_page(612, 160)
        obj = pdf.PdfObject(raw.FPDFPageObj_NewTextObj(doc, b'Helvetica', 12), pdf=doc)
        chars = (ctypes.c_ushort * (len(TEXT) + 1))(*map(ord, TEXT), 0)
        if not raw.FPDFText_SetText(obj, chars):
            raise RuntimeError('Không tạo được lớp chữ PDF fixture.')
        raw.FPDFPageObj_Transform(obj, 1, 0, 0, 1, 20, 75)
        page.insert_obj(obj)
        page.gen_content()
        doc.save(out)
    return out.getvalue()


def scan_pdf(image):
    out = io.BytesIO()
    image.convert('RGB').save(out, 'PDF', resolution=150)
    return out.getvalue()


def test_text_pdf_bypasses_ocr(monkeypatch):
    pytest.importorskip('pypdfium2')
    monkeypatch.setattr(ocr, '_image', lambda img: pytest.fail('PDF có lớp chữ không được gọi OCR'))
    text, meta = ocr.read_document(text_pdf(), MIME)
    assert text == TEXT and meta['ocr_pages'] == 0 and meta['pages'] == 1


def test_scan_pdf_renders_at_300dpi(monkeypatch):
    pytest.importorskip('pypdfium2')

    def recognize(img):
        assert img.size == (200, 100)
        return 'Thử việc', None

    monkeypatch.setattr(ocr, '_image', recognize)
    text, meta = ocr.read_document(scan_pdf(Image.new('RGB', (100, 50), 'white')), MIME)
    assert text == 'Thử việc' and meta['ocr_pages'] == 1 and meta['pages'] == 1
