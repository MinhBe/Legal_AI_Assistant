"""Kiểm Word chuyển đổi mà không dùng OCR/LLM qua mạng."""
from io import BytesIO
from subprocess import TimeoutExpired

import pymupdf
import pytest
from docx import Document
from PIL import Image


def pdf_bytes(count=1, *, table=False, scan=False):
    with pymupdf.open() as pdf:
        for _ in range(count):
            page = pdf.new_page()
            if scan:
                pixmap = pymupdf.Pixmap(pymupdf.csRGB, 1, 1, b'\xff\xff\xff', False)
                page.insert_image((0, 0, 100, 100), pixmap=pixmap)
            if table:
                page.draw_rect((40, 40, 340, 110))
                page.draw_line((190, 40), (190, 110))
                page.draw_line((40, 75), (340, 75))
                for x, y, text in [(50, 62, 'Name'), (200, 62, '______'),
                                   (50, 95, 'Address'), (200, 95, '......')]:
                    page.insert_text((x, y), text)
        return pdf.tobytes()


def test_pdf_table():
    from app.agentic_demo.forms.convert import normalize

    result = normalize(pdf_bytes(table=True), 'table.pdf')
    word = Document(BytesIO(result.word))
    assert result.engine == 'pdf2docx'
    assert len(word.tables) == 1 and len(word.tables[0].rows) == 2
    assert word.tables[0].cell(0, 0).text == 'Name'
    assert word.tables[0].cell(1, 0).text == 'Address'


@pytest.mark.parametrize('fmt,suffix', [('PNG', 'png'), ('JPEG', 'jpg'), ('JPEG', 'jpeg'),
                                      ('TIFF', 'tif'), ('TIFF', 'tiff'), ('WEBP', 'webp')])
def test_ocr_word(monkeypatch, fmt, suffix):
    from app.agentic_demo.forms import ocr
    from app.agentic_demo.forms.convert import normalize
    from app.agentic_demo.forms.extract import BLANK

    def stub(png):
        assert png.startswith(b'\x89PNG')
        return [{'text': 'Đơn nghỉ phép'}, {'table': [['Họ và tên', '. . . .']]}]

    monkeypatch.setenv('DEMO_FORMS_OCR', 'rapidocr')
    monkeypatch.setattr(ocr, 'rapid_blocks', stub)
    source = BytesIO()
    Image.new('RGB', (100, 100)).save(source, fmt)
    result = normalize(source.getvalue(), 'anh.' + suffix)
    doc = Document(BytesIO(result.word))
    assert result.source_format == fmt.lower()
    assert result.engine == 'rapidocr' and 'OCR' in result.warnings[0]
    assert doc.paragraphs[0].text == 'Đơn nghỉ phép'
    assert doc.styles['Normal'].font.name == 'Times New Roman'
    assert doc.styles['Normal'].font.size.pt == 13
    assert BLANK.fullmatch(doc.tables[0].cell(0, 1).text)


def test_scan_and_limit(monkeypatch):
    from app.agentic_demo.forms import ocr
    from app.agentic_demo.forms.content import UploadError
    from app.agentic_demo.forms.convert import normalize

    calls = []
    monkeypatch.setenv('DEMO_FORMS_OCR', 'rapidocr')
    monkeypatch.setattr(ocr, 'rapid_blocks', lambda png: calls.append(png) or [{'text': 'Tên: ……'}])
    assert normalize(pdf_bytes(2, scan=True), 'scan.pdf').engine == 'rapidocr'
    assert len(calls) == 2
    with pytest.raises(UploadError, match='10 trang') as error:
        normalize(pdf_bytes(11), 'scan.pdf')
    assert error.value.status == 422 and len(calls) == 2
    with pytest.raises(UploadError) as error:
        normalize(pdf_bytes(), 'gia.jpg')
    assert error.value.status == 415


def test_legacy_fallback(monkeypatch):
    from app.agentic_demo.forms import legacy
    from app.agentic_demo.forms.convert import normalize

    def com_timeout(*_):
        raise TimeoutExpired('worker', 60)

    monkeypatch.setattr(legacy, 'verify_doc', lambda _: None)
    monkeypatch.setattr(legacy, 'word_com', com_timeout)
    monkeypatch.setattr(legacy, 'antiword', lambda _: 'Đơn nghỉ phép\nHọ và tên: ……')
    result = normalize(bytes.fromhex('D0CF11E0A1B11AE1'), 'mau.doc')
    assert result.source_format == 'doc' and result.engine == 'antiword'
    assert '60 giây' in result.warnings[0]
    assert Document(BytesIO(result.word)).paragraphs[1].text == 'Họ và tên: ……'


def test_word_tab_and_links():
    from app.agentic_demo.forms.convert import normalize
    from docx.enum.text import WD_TAB_LEADER
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches

    doc = Document()
    p = doc.add_paragraph('Tôi tên là: ')
    p.paragraph_format.tab_stops.add_tab_stop(Inches(.45))
    p.paragraph_format.tab_stops.add_tab_stop(Inches(3), leader=WD_TAB_LEADER.DOTS)
    p.add_run('\t')
    run = p.add_run('Chữ liên kết')
    link = OxmlElement('w:hyperlink')
    link.set(qn('r:id'), p.part.relate_to('https://example.invalid/template',
                                        'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink',
                                        is_external=True))
    p._p.append(link)
    link.append(run._r)
    buf = BytesIO()
    doc.save(buf)
    normalized = Document(BytesIO(normalize(buf.getvalue(), 'mau.docx').word))
    assert normalized.paragraphs[0].text == 'Tôi tên là: ……\tChữ liên kết'
    assert not any(rel.is_external for rel in normalized.part.rels.values())


def test_dahl_vision_auto_fallback(monkeypatch):
    from app.agentic_demo.forms import ocr

    monkeypatch.setenv('DEMO_FORMS_OCR', 'auto')
    monkeypatch.setattr(ocr, 'dahl_vision', lambda: (object(), 'test-vision'))
    monkeypatch.setattr(ocr, 'rapid_blocks', lambda _: [{'text': 'OCR tại máy'}])
    monkeypatch.setattr(ocr, 'vision_blocks', lambda *_: [{'table': [['Họ tên', '……']]}])
    assert ocr.recognize(b'test') == ([{'table': [['Họ tên', '……']]}], 'dahl-vision')
    monkeypatch.setattr(ocr, 'vision_blocks', lambda *_: [{'table': [[]]}])
    assert ocr.recognize(b'test') == ([{'text': 'OCR tại máy'}], 'rapidocr')


def test_forms_keeps_dahl_fallback_but_never_deepseek(monkeypatch):
    from types import SimpleNamespace

    from app.agentic_demo.forms import api

    host = 'https://inference.dahl.global/v1'

    class Model:
        openai_api_base = host
        model_name = api.FORMS_MODEL

        def __init__(self):
            self.fallback_pairs = [('model-khac', 'k1'), ('deepseek-ai/DeepSeek-V4', 'k2')]

        def with_config(self, _):
            return self

        def bind(self, **_):
            return self

    monkeypatch.setattr(api, '_provider_settings', lambda: SimpleNamespace(
        cloud_route=lambda: SimpleNamespace(base_url=host)))
    model = Model()
    monkeypatch.setattr(api, 'dahl_chat_model', lambda config, route, **kw: (
        model if kw['model'] == api.FORMS_MODEL else pytest.fail('Sai model DAHL chính')))
    assert api._model().fallback_pairs == [('model-khac', 'k1')]
    monkeypatch.setattr(api, '_provider_settings', lambda: SimpleNamespace(
        cloud_route=lambda: SimpleNamespace(base_url='https://api.deepseek.com/v1')))
    with pytest.raises(RuntimeError, match='gateway DAHL'):
        api._model()
