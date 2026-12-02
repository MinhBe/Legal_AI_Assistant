"""Dùng LLM giả để kiểm từng bước trước khi gọi gateway thật."""
import json
from importlib.util import find_spec
from io import BytesIO
from zipfile import ZipFile

import pytest
from docx import Document
from docx.shared import Pt
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage


class FakeModel:
    def invoke(self, messages):
        if 'đặt tên' in messages[0].content:
            data = [dict(id=f's{i:03}', name=f'truong_{i}', label=f'Trường {i}', type='text',
                         required=i != 5, hint='Nhập nội dung') for i in range(1, 6)]
        else:
            data = {'truong_1': '<img src=x onerror=alert(1)>', 'truong_2': 'Hà Nội'}
        return AIMessage(content=json.dumps(data))


@pytest.fixture
def sample():
    doc = Document()
    p = doc.add_paragraph('Họ và tên: ')
    run = p.add_run('...')
    run.bold = True
    run.font.size = Pt(16)
    p.add_run('...')
    p.add_run(' (ký tên)').italic = True
    doc.add_table(rows=1, cols=1).cell(0, 0).text = 'Địa chỉ: ___'
    doc.sections[0].header.paragraphs[0].text = 'Mã: [ ]'
    doc.sections[0].footer.paragraphs[0].text = 'Ghi chú: ……'
    doc.add_paragraph('Vị trí: ___')
    buffer = BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def test_extract_render_preserves_structure(sample):
    from app.agentic_demo.forms.extract import extract, render

    raw, fields = extract(sample, 'don.docx', FakeModel)
    assert [field.id for field in fields] == ['s001', 's002', 's003', 's004', 's005']
    original = Document(BytesIO(sample))
    result, preview = render(raw, {field.id: '<thử>\ndòng hai' for field in fields})
    filled = Document(BytesIO(result))
    assert filled.paragraphs[0].text == 'Họ và tên: <thử>\ndòng hai (ký tên)'
    assert [r.bold for r in filled.paragraphs[0].runs] == [r.bold for r in original.paragraphs[0].runs]
    assert filled.paragraphs[0].runs[1].font.size == Pt(16)
    assert filled.paragraphs[0].runs[-1].italic
    assert filled.tables[0].cell(0, 0).text == 'Địa chỉ: <thử>\ndòng hai'
    assert filled.sections[0].header.paragraphs[0].text.startswith('Mã: <thử>')
    assert filled.sections[0].footer.paragraphs[0].text.startswith('Ghi chú: <thử>')
    assert '&lt;thử&gt;' in preview and '<thử>' not in preview


def _pdf(text):
    stream = f'BT /F1 12 Tf 60 700 Td ({text}) Tj ET'.encode()
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>', b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
               b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R '
               b'/Resources << /Font << /F1 5 0 R >> >> >>',
               f'<< /Length {len(stream)} >>\nstream\n'.encode() + stream + b'\nendstream',
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    data, offsets = bytearray(b'%PDF-1.4\n'), []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f'{i} 0 obj\n'.encode() + obj + b'\nendobj\n')
    start = len(data)
    data.extend(b'xref\n0 6\n0000000000 65535 f \n')
    for offset in offsets:
        data.extend(f'{offset:010d} 00000 n \n'.encode())
    data.extend(f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode())
    return bytes(data)


@pytest.mark.skipif(not find_spec('pymupdf'), reason='Thiếu bộ đọc PDF cục bộ')
def test_text_pdf_to_editable_word(monkeypatch):
    from app.agentic_demo.forms import ocr
    from app.agentic_demo.forms.content import UploadError
    from app.agentic_demo.forms.extract import extract_upload, render

    class PDFModel:
        def invoke(self, messages):
            candidates = json.loads(messages[1].content)
            assert [(c['id'], c['left'].strip()) for c in candidates] == [('s001', 'Ho va ten:')]
            return AIMessage(content=json.dumps([dict(id='s001', name='ho_va_ten', label='Họ và tên',
                                                      type='text', required=True)]))

    source, row, kind = extract_upload(_pdf('Ho va ten: ___'), 'mau.pdf', PDFModel)
    assert kind == 'pdf' and row.fields[0].name == 'ho_va_ten'
    filled, _ = render(source, {'s001': 'Nguyễn Văn A'})
    assert 'Ho va ten: Nguyễn Văn A' in [p.text for p in Document(BytesIO(filled)).paragraphs]
    monkeypatch.setenv('DEMO_FORMS_OCR', 'rapidocr')
    monkeypatch.setattr(ocr, 'rapid_blocks', lambda _: [])
    with pytest.raises(UploadError) as error:
        extract_upload(_pdf(''), 'rong.pdf', PDFModel)
    assert error.value.status == 422


@pytest.fixture
def api(monkeypatch, tmp_path):
    from app.agentic_demo.forms import api as forms

    monkeypatch.setenv('AGENTIC_DEMO_LOCAL', '1')
    monkeypatch.setenv('DEMO_MODE', 'true')
    from app.agentic_demo.server import app

    service = forms.Forms(tmp_path, FakeModel)
    app.dependency_overrides[forms.get_forms] = lambda: service
    try:
        with TestClient(app, base_url='http://localhost', client=('127.0.0.1', 50123)) as client:
            yield client, tmp_path
    finally:
        app.dependency_overrides.pop(forms.get_forms, None)


def test_forms_api(sample, api):
    client, root = api
    url = '/api/demo/forms'
    admin, lawyer = {'X-Demo-Role': 'admin'}, {'X-Demo-Role': 'lawyer'}
    uploaded = {'file': ('don.docx', sample, 'application/octet-stream')}
    def send(path, **kwargs):
        return client.post(url + path, **kwargs)

    assert client.get('/forms').status_code == 200
    assert client.get(url + '/templates').status_code == 403
    with TestClient(client.app, base_url='http://localhost', client=('192.0.2.25', 50123)) as remote:
        assert remote.get(url + '/templates', headers=admin).status_code == 403
    assert send('/templates', headers=lawyer, files=uploaded).status_code == 403
    assert send('/templates', headers=admin, files={'file': ('don.docx', b'fake',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document')}).status_code == 415
    assert send('/templates', headers=admin, files={'file': ('don.docx', b'x' * (10 * 1024**2 + 1))}).status_code == 413
    response = send('/templates', headers=admin, files=uploaded)
    assert response.status_code == 201, response.text
    draft = response.json()
    tid = draft['id']
    assert draft['version'] == 1 and not draft['approved']
    assert draft['source_format'] == 'docx' and draft['conversion'] == {'engine': 'native', 'warnings': []}
    assert client.get(url + '/templates', headers=lawyer).json() == []
    request = {'template_id': tid, 'description': 'Tên giả chỉ để kiểm PII'}
    assert send('/fill', headers=admin, json=request).status_code == 403
    assert send('/fill', headers=lawyer, json=request).status_code == 404
    path = url + '/templates/' + tid
    approval = {key: draft[key] for key in ('title', 'fields')}
    approval['approved'] = True
    assert client.put(path, headers=lawyer, json=approval).status_code == 403
    approved = client.put(path, headers=admin, json=approval).json()
    assert approved['approved'] and approved['version'] == 2
    form = send('/fill', headers=lawyer, json=request).json()
    assert form['status'] == 'missing_required' and form['missing'] == ['truong_3', 'truong_4']
    thread = '/fill/' + form['thread_id']
    approval['title'] = 'Phiên bản mới hơn'
    approval['fields'][0]['name'] = 'ten_moi'
    assert client.put(path, headers=admin, json=approval).json()['version'] == 3
    assert client.get(path, headers=lawyer).json()['version'] == 3
    assert send(thread, headers=lawyer, json={'approved': True, 'values': form['values']}).json()['missing'] == form['missing']
    values = {**form['values'], 'truong_3': 'Kế toán', 'truong_4': 'Mã thử'}
    assert send(thread, headers=lawyer, json={'approved': False, 'values': values}).json()['status'] == 'pending_review'
    done = send(thread, headers=lawyer, json={'approved': True, 'values': values}).json()
    assert done['status'] == 'ok' and '&lt;img' in done['preview_html'] and '<img' not in done['preview_html']
    assert done['template_version'] == 2
    assert send(thread, headers=lawyer, json={'approved': True, 'values': values}).status_code == 404
    doc_url = url + '/documents/' + done['document_id'] + '.docx'
    assert client.get(doc_url, headers=admin).status_code == 403
    download = client.get(doc_url, headers=lawyer)
    assert download.status_code == 200
    filled = Document(BytesIO(download.content))
    assert filled.paragraphs[0].text.startswith('Họ và tên: <img')
    assert filled.sections[0].footer.paragraphs[0].text == 'Ghi chú: '
    with ZipFile(BytesIO(download.content)) as archive:
        assert all(b'{{F2_' not in archive.read(name) for name in archive.namelist() if name.endswith('.xml'))
    trace = ''.join(p.read_text(encoding='utf-8') for p in (root / 'trace').glob('*.json'))
    assert 'missing_required' in trace and 'Tên giả' not in trace and '<img' not in trace and 'Hà Nội' not in trace


def test_ocr_conversion_metadata(api, monkeypatch):
    from PIL import Image

    from app.agentic_demo.forms import ocr

    client, root = api
    monkeypatch.setenv('DEMO_FORMS_OCR', 'rapidocr')
    monkeypatch.setattr(ocr, 'rapid_blocks', lambda _: [{'text': f'Trường {i}: ……'} for i in range(5)])
    image = BytesIO()
    Image.new('RGB', (60, 60)).save(image, 'PNG')
    url = '/api/demo/forms/templates'
    headers = {'X-Demo-Role': 'admin'}
    response = client.post(url, headers=headers, files={'file': ('mau.png', image.getvalue(), 'image/png')})
    assert response.status_code == 201, response.text
    row = response.json()
    assert row['source_format'] == 'png'
    assert row['conversion']['engine'] == 'rapidocr' and 'admin' in row['conversion']['warnings'][0]
    assert Document(root / 'templates' / row['id'] / 'template.docx').paragraphs[0].text.endswith('{{F2_s001}}')
    payload = {key: row[key] for key in ('title', 'fields')}
    edited = client.put(url + '/' + row['id'], headers=headers, json={**payload, 'approved': True})
    assert edited.status_code == 200 and edited.json()['conversion'] == row['conversion']


def test_review_errors_name_every_bad_field_in_plain_words():
    """Minh 02/12: lỗi phải chỉ rõ ô nào sai, sai gì, nhập thế nào."""
    import pytest

    from types import SimpleNamespace as NS

    from app.agentic_demo.forms.workflow import _validated

    template = NS(fields=[NS(name='ngay', label='Ngày', type='number', choices=[]),
                          NS(name='ngay_sinh', label='Ngày sinh', type='date', choices=[]),
                          NS(name='ngay_cap', label='Ngày cấp', type='date', choices=[])])
    with pytest.raises(ValueError) as err:
        _validated(template, {'ngay': '31/11/2026', 'ngay_sinh': '31/11/2001', 'ngay_cap': '12/12/2025'},
                   strict=True)
    text = str(err.value)
    assert 'Có 2 ô cần sửa' in text and 'Ô "Ngày": chỉ nhận một con số' in text
    assert 'Ô "Ngày sinh": ngày 31/11/2001 không có thật' in text and 'Ngày cấp' not in text
    assert _validated(template, {'ngay': '2', 'ngay_cap': '12/12/2025'}, strict=True)['ngay_cap'] == '2025-12-12'
