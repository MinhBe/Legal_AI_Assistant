"""Ràng buộc schema do model đề xuất và dữ liệu do luật sư duyệt."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Slot = Annotated[str, StringConstraints(pattern=r'^s[0-9]{3}$')]
Name = Annotated[str, StringConstraints(pattern=r'^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$', max_length=64)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Hint = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]
Value = Annotated[str, StringConstraints(max_length=4000)] | bool | None
Values = Annotated[dict[Name, Value], Field(max_length=24)]


class FormField(BaseModel):
    model_config = ConfigDict(extra='forbid')

    id: Slot
    name: Name
    label: Label
    type: Literal['text', 'date', 'number', 'choice', 'checkbox', 'long_text']
    required: bool
    hint: Hint = ''
    choices: list[Label] = Field(default_factory=list, max_length=30)

    @model_validator(mode='after')
    def check_choices(self):
        if self.type == 'choice':
            if len(set(self.choices)) != len(self.choices) or len(self.choices) < 2:
                raise ValueError('Trường lựa chọn cần ít nhất hai đáp án khác nhau.')
        elif self.choices:
            raise ValueError('Chỉ trường lựa chọn mới có danh sách đáp án.')
        return self


Fields = Annotated[list[FormField], Field(min_length=1, max_length=24)]


class TemplateEdit(BaseModel):
    model_config = ConfigDict(extra='forbid')

    title: Label
    fields: Fields
    approved: bool

    @model_validator(mode='after')
    def check_unique(self):
        if len({f.id for f in self.fields}) != len(self.fields) or len({f.name for f in self.fields}) != len(self.fields):
            raise ValueError('Mỗi vị trí và tên trường phải là duy nhất.')
        return self


SourceFormat = Literal['docx', 'doc', 'pdf', 'png', 'jpeg', 'tiff', 'webp']


class Conversion(BaseModel):
    engine: str
    warnings: list[str] = Field(default_factory=list)


class SlotLocation(BaseModel):
    part: Literal['body', 'header', 'footer']
    paragraph: int
    in_table: bool
    left: str
    right: str
    cell_label: str
    blank: str


class Template(TemplateEdit):
    id: str
    version: int
    source_type: SourceFormat  # Tương thích thư viện và client F2.
    source_format: SourceFormat
    conversion: Conversion
    schema_source: Literal['ai', 'local', 'unknown'] = 'unknown'
    locations: dict[Slot, SlotLocation] = Field(default_factory=dict)

    @model_validator(mode='before')
    @classmethod
    def read_f2(cls, data):
        if isinstance(data, dict) and 'source_format' not in data and 'source_type' in data:
            return {**data, 'source_format': data['source_type'], 'conversion': {
                'engine': 'native' if data['source_type'] == 'docx' else 'pdf-text',
                'warnings': [] if data['source_type'] == 'docx' else ['Mẫu F2 được dựng lại từ lớp chữ PDF.'],
            }}
        return data
