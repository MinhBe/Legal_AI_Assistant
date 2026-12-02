"""Tạo hai mẫu giả khi thư mục chưa có mẫu của người dùng."""
from pathlib import Path
from sys import argv

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[2] / 'data/form-samples'


def make(title, subtitle, rows):
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.2)
    section.header.paragraphs[0].add_run('LAWVN LAB   /   BIỂU MẪU DEMO').bold = True
    section.footer.paragraphs[0].add_run('Mẫu minh họa — cần luật sư đối chiếu trước khi sử dụng.').italic = True
    normal = doc.styles['Normal']
    normal.font.name, normal.font.size = 'Times New Roman', Pt(12)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(title)
    run.bold, run.font.size = True, Pt(20)
    run.font.color.rgb = RGBColor.from_string('174D43')
    p = doc.add_paragraph(subtitle)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    table = doc.add_table(rows=0, cols=2)
    table.style = 'Table Grid'
    for label, blank in rows:
        a, b = table.add_row().cells
        a.paragraphs[0].add_run(label).bold = True
        b.paragraphs[0].add_run(blank)
    return doc


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    if '--demo-samples' not in argv and any(
        p.is_file() and p.suffix.lower() in {'.doc', '.docx', '.pdf', '.png', '.jpeg', '.jpg', '.tif', '.tiff'}
        for p in ROOT.iterdir()
    ):
        print('Thư mục đã có mẫu; không tạo đè.')
        return
    doc = make('ĐƠN XIN VIỆC', 'Kính gửi bộ phận tuyển dụng',
               [('Vị trí ứng tuyển', '___'), ('Địa chỉ liên hệ', '……'), ('Ngày làm đơn', '___')])
    p = doc.add_paragraph()
    p.add_run('Họ và tên: ').bold = True
    p.add_run('...').underline = True
    p.add_run('...')
    doc.add_paragraph('Kinh nghiệm và nguyện vọng: ……')
    save_sample(doc, 'Don xin viec.docx')
    contract = make('HỢP ĐỒNG LAO ĐỘNG', 'Bản rút gọn để kiểm tra điền biểu mẫu',
                    [('Tên đơn vị', '___'), ('Người lao động', '……'), ('Mức lương (VND)', '___')])
    contract.add_paragraph('Công việc: ......')
    contract.add_paragraph('Ngày bắt đầu: ___')
    contract.add_paragraph('Đã xác nhận thông tin: [ ]')
    save_sample(contract, 'Hop dong lao dong ngan.docx')


def save_sample(doc, name):
    try:
        with (ROOT / name).open('xb') as file:
            doc.save(file)
    except FileExistsError:
        print(f'Giữ nguyên: {name}')
    else:
        print(f'Đã tạo: {name}')


if __name__ == '__main__':
    main()
