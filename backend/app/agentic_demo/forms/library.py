"""Giữ các phiên bản schema bất biến để phiên điền không đổi mẫu giữa chừng."""
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from .convert import normalize
from .extract import extract_upload
from .schema import Conversion, Template


def _atomic(path, data):
    temp = path.with_name(f'.{uuid4().hex}.tmp')
    try:
        temp.write_bytes(data)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


class Library:
    def __init__(self, root: Path):
        self.root = root
        self.templates = root / 'templates'

    def create(self, raw, filename, model_factory):
        converted = normalize(raw, filename)
        word, edit, source_type = extract_upload(converted, filename, model_factory)
        row = Template(**edit.model_dump(), id=uuid4().hex, version=1, source_type=source_type,
                       source_format=source_type,
                       conversion=Conversion(engine=converted.engine, warnings=list(converted.warnings)))
        folder = self.templates / row.id
        folder.mkdir(parents=True)
        _atomic(folder / 'template.docx', word)
        # Giữ file gốc để dựng lại template khi bộ chuyển đổi tốt hơn, không bắt admin tải lại.
        _atomic(folder / 'source.bin', raw)
        return self._write(row)

    def _write(self, row):
        _atomic(self.templates / row.id / f'v{row.version:06d}.json', row.model_dump_json(indent=2).encode('utf-8'))
        return row

    def get(self, ident, *, approved_only=False):
        for path in sorted((self.templates / ident).glob('v*.json'), reverse=True):
            row = Template.model_validate_json(path.read_bytes())
            if not approved_only or row.approved:
                return row
        raise LookupError

    def list(self, *, approved_only):
        rows = []
        for folder in self.templates.glob('*'):
            if folder.is_dir():
                try:
                    rows.append(self.get(folder.name, approved_only=approved_only))
                except LookupError:
                    continue
        return sorted(rows, key=lambda row: (row.title.casefold(), row.id))

    def edit(self, ident, edit):
        row = self.get(ident)
        if {field.id for field in row.fields} != {field.id for field in edit.fields}:
            raise ValueError('Không thể thêm hoặc xóa mã vị trí trong tệp Word.')
        updated = Template(**edit.model_dump(), id=ident, version=row.version + 1,
                           source_type=row.source_type, source_format=row.source_format, conversion=row.conversion)
        return self._write(updated)

    def raw(self, ident):
        return (self.templates / ident / 'template.docx').read_bytes()

    def document(self, ident, scope):
        # Cùng thư mục out để trình bày; tên không chứa tài khoản hoặc thông tin khách.
        owner = sha256(scope.encode()).hexdigest()[:24]
        return self.root / 'out' / f'{owner}-{ident}.docx'

    def publish(self, raw, scope):
        ident = uuid4().hex
        path = self.document(ident, scope)
        path.parent.mkdir(parents=True, exist_ok=True)
        _atomic(path, raw)
        return ident
