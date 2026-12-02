"""Kiểm gói Word trước khi dò trường, kể cả Word do bộ chuyển đổi tạo ra."""
import re
from io import BytesIO
from urllib.parse import urlsplit
from zipfile import BadZipFile, ZipFile

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree

MAX_UPLOAD = 10 * 1024**2
_WORD = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'
_HYPERLINK = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink'


def _web_field(code):
    return re.fullmatch(r'HYPERLINK\s+"https?://[^"\\\s]+"', code.strip(), re.IGNORECASE) is not None


def _strip_web_fields(element):
    stack = []
    for node in list(element.iter(qn('w:fldChar'), qn('w:instrText'))):
        if node.tag == qn('w:instrText'):
            if _web_field(node.text or ''):
                node.getparent().remove(node)
                if stack:
                    stack[-1] = (stack[-1][0], True)
            continue
        kind = node.get(qn('w:fldCharType'))
        if kind == 'begin':
            stack.append(([node], False))
        elif stack:
            controls, stripped = stack[-1]
            controls.append(node)
            if kind == 'end':
                stack.pop()
                if stripped:
                    for control in controls:
                        control.getparent().remove(control)


class UploadError(ValueError):
    def __init__(self, message, status=415):
        super().__init__(message)
        self.status = status


def _xml(raw):
    root = etree.fromstring(raw, etree.XMLParser(resolve_entities=False, no_network=True))
    if root.getroottree().docinfo.doctype:
        raise UploadError('Không hỗ trợ khai báo DTD trong tệp Word.')
    return root


def _strip_web_links(doc):
    # Chỉ giữ chữ và định dạng hiển thị, không mang đích ngoài sang Word xuất.
    for part in [doc.part.package, *doc.part.package.parts]:
        links = {key for key, rel in part.rels.items() if rel.is_external and rel.reltype == _HYPERLINK}
        if not links:
            continue
        if hasattr(part, 'element'):
            for link in list(part.element.iter(qn('w:hyperlink'))):
                if link.get(qn('r:id')) not in links:
                    continue
                for child in list(link):
                    link.addprevious(child)
                link.getparent().remove(link)
        for key in links:
            del part.rels[key]
    return doc


def _word(raw):
    try:
        with ZipFile(BytesIO(raw)) as archive:
            entries = archive.infolist()
            names = {entry.filename for entry in entries}
            if (len(entries) > 600 or len(names) != len(entries)
                    or sum(entry.file_size for entry in entries) > 60 * 1024**2
                    or not {'word/document.xml', '_rels/.rels', '[Content_Types].xml'} <= names):
                raise UploadError('Gói Word không hợp lệ hoặc quá lớn.')
            types = _xml(archive.read('[Content_Types].xml'))
            if not any(node.get('PartName') == '/word/document.xml' and node.get('ContentType') == _WORD
                       for node in types):
                raise UploadError('Không phải tệp Word .docx chuẩn.')
            for name in names:
                lower = name.lower()
                if lower.startswith(('word/embeddings/', 'word/activex/')) or 'vbaproject' in lower:
                    raise UploadError('Không hỗ trợ Word chứa macro hoặc đối tượng nhúng.')
                if lower.endswith('.rels'):
                    for rel in _xml(archive.read(name)):
                        if rel.get('TargetMode', '').lower() != 'external':
                            continue
                        if rel.get('Type') != _HYPERLINK or urlsplit(rel.get('Target', '')).scheme not in {'http', 'https'}:
                            raise UploadError('Không hỗ trợ Word chứa liên kết hoặc tài nguyên ngoài.')
                if lower.startswith('word/') and lower.endswith('.xml'):
                    node = _xml(archive.read(name))
                    if node.xpath('//*[local-name()="instrText" or local-name()="fldSimple" '
                                  'or local-name()="altChunk" or local-name()="object"]'):
                        # Cho phép trường đánh số trang phổ biến nhưng không cho trường tải/chạy dữ liệu ngoài.
                        for field in node.xpath('//*[local-name()="instrText" or local-name()="fldSimple"]'):
                            code = (field.text or '').strip() if etree.QName(field).localname == 'instrText' else next(
                                (value.strip() for key, value in field.attrib.items()
                                 if etree.QName(key).localname == 'instr'), '')
                            if (name == 'word/document.xml' and field.tag == qn('w:instrText')
                                    and _web_field(code)):
                                continue  # Chỉ nhận dạng để loại bỏ mã, không chuyển link sang Word xuất.
                            if code and code.upper().split()[0] not in {'PAGE', 'NUMPAGES', 'SECTIONPAGES'}:
                                raise UploadError('Word có trường động không được hỗ trợ.')
                        if node.xpath('//*[local-name()="altChunk" or local-name()="object"]'):
                            raise UploadError('Word chứa đối tượng nhúng không được hỗ trợ.')
        doc = Document(BytesIO(raw))
        _strip_web_fields(doc.element)
        return _strip_web_links(doc)
    except UploadError:
        raise
    except (BadZipFile, KeyError, ValueError, RuntimeError, OSError, etree.Error) as exc:
        raise UploadError('Không mở được tệp Word hợp lệ.') from exc


def editable_tabs(doc):
    # Tab có dấu dẫn chấm nhìn như ô trống nhưng Word không lưu các dấu chấm dưới dạng chữ.
    for part in [doc.part, *doc.part.related_parts.values()]:
        if not hasattr(part, 'element'):
            continue
        for para in part.element.iter(qn('w:p')):
            stops, tabs = para.xpath('./w:pPr/w:tabs/w:tab'), para.xpath('./w:r/w:tab')
            dotted = [s for s in stops if s.get(qn('w:leader')) == 'dot']
            if len(tabs) != 1 or len(dotted) != 1:
                continue
            if len(stops) > 1:
                inline = para.xpath('./w:r/w:t | ./w:r/w:tab')
                prefix = ''.join(node.text or '' for node in inline[:inline.index(tabs[0])])
                # Bỏ qua các điểm tab thụt lề ngắn đã nằm trước nhãn hiện có.
                if dotted[0] is not stops[-1] or len(prefix.strip()) < 9 or any(
                    not s.get(qn('w:pos'), '').isdigit() or int(s.get(qn('w:pos'))) > 720 for s in stops[:-1]
                ):
                    continue
            blank = OxmlElement('w:t')
            blank.text = '……'
            tabs[0].addprevious(blank)
            dotted[0].set(qn('w:leader'), 'none')
    return doc


def read_upload(raw, filename):
    from .convert import Converted, normalize

    # Library truyền hiện vật đã chuẩn hóa để F2 giữ tên gốc và không chuyển đổi lại.
    source = raw if isinstance(raw, Converted) else normalize(raw, filename)
    return _word(source.word), source.source_format
