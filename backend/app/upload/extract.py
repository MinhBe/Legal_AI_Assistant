"""Đọc tài liệu; chỉ dùng engine OCR được chọn khi trang không có lớp chữ."""

from __future__ import annotations

import io
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from math import ceil
from pathlib import Path

from PIL import Image, ImageSequence

from .tesseract import ocr_image

MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 50
MIN_TEXT_CHARS = 30  # trang PDF ít hơn ngần này ký tự không trắng -> coi là bản scan

PDF_MIME = "application/pdf"
DOCX_MIME = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)
IMAGE_MIMES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".bmp": "image/bmp",
    ".webp": "image/webp",
}
TEXT_MIMES = {".txt": "text/plain", ".md": "text/markdown"}

_SENTENCE_END = ".:;!?\"”)]"
_PAGE_NO = re.compile(r"^\s*(?:-\s*)?(?:trang\s+)?\d{1,3}(?:\s*/\s*\d{1,3})?(?:\s*-)?\s*$", re.I)
_FOOTNOTE = re.compile(r"^\d{1,2}\s+[^\d\s.)]")

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"


class UnsupportedFile(ValueError):
    """Định dạng không hỗ trợ, hoặc tệp hỏng."""


class TooLarge(ValueError):
    """Tệp quá lớn hoặc quá nhiều trang."""


@dataclass
class PageText:
    page: int  # 1-based
    text: str
    method: str  # "text" | "ocr" | "docx" | "plain"
    conf: float | None = None  # độ tin cậy trung bình 0..1, chỉ trang OCR


@dataclass
class Extraction:
    filename: str
    mime: str
    pages: list[PageText]

    @property
    def text(self) -> str:
        out = ""
        for p in self.pages:
            if not p.text:
                continue
            if out:
                out += "\n" if out.rstrip()[-1] not in _SENTENCE_END else "\n\n"
            out += p.text
        return out

    @property
    def ocr_pages(self) -> int:
        return sum(1 for p in self.pages if p.method == "ocr")

    @property
    def mean_conf(self) -> float | None:
        confs = [p.conf for p in self.pages if p.method == "ocr" and p.conf is not None]
        return sum(confs) / len(confs) if confs else None


OcrEngine = Callable[[Image.Image], tuple[str, float | None]]


def extract(data: bytes, filename: str, *, ocr: OcrEngine | None = None,
            min_text_chars: int = MIN_TEXT_CHARS, max_pixels: int | None = None) -> Extraction:
    """Đọc tệp -> danh sách trang kèm phương pháp lấy chữ."""
    if len(data) > MAX_BYTES:
        raise TooLarge(f"tệp lớn hơn {MAX_BYTES} byte")
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".pdf":
            _check_magic(data, b"%PDF", suffix)
            if b"%%EOF" not in data:
                raise UnsupportedFile("PDF thiếu dấu kết thúc.")
            mime, pages = PDF_MIME, _pdf_pages(data, ocr or ocr_image, min_text_chars, max_pixels)
        elif suffix in IMAGE_MIMES:
            magic = {"image/png": PNG_MAGIC, "image/jpeg": JPEG_MAGIC}.get(
                IMAGE_MIMES[suffix]
            )
            if magic:
                _check_magic(data, magic, suffix)
            mime, pages = IMAGE_MIMES[suffix], _image_pages(data, ocr or ocr_image, max_pixels)
        elif suffix == ".docx":
            mime, pages = DOCX_MIME, _docx_pages(data)
        elif suffix in TEXT_MIMES:
            mime, pages = TEXT_MIMES[suffix], _plain_pages(data)
        else:
            raise UnsupportedFile(f"không hỗ trợ định dạng {suffix or filename!r}")
    except (UnsupportedFile, TooLarge):
        raise
    except RuntimeError:  # lỗi OCR: thiếu tesseract / tesseract hỏng
        raise
    except Exception as exc:  # tệp hỏng: thư viện đọc ném đủ loại lỗi
        raise UnsupportedFile(f"không đọc được {filename}: {exc}") from exc
    return Extraction(filename=filename, mime=mime, pages=pages)


def _pdf_pages(data: bytes, ocr: OcrEngine, min_chars: int, max_pixels: int | None) -> list[PageText]:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:
        raise RuntimeError("Đọc PDF cần pypdfium2 trong môi trường local.") from exc
    try:
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise UnsupportedFile("PDF không hợp lệ.") from exc
    try:
        if len(doc) > MAX_PAGES:
            raise TooLarge(f"tệp có hơn {MAX_PAGES} trang")
        pages = []
        footnotes: list[str] = []
        for i in range(len(doc)):
            page = doc[i]
            text = _normalize(page.get_textpage().get_text_range())
            if sum(not ch.isspace() for ch in text) < min_chars:
                scale = 300 / 72
                if max_pixels and ceil(page.get_width() * scale) * ceil(page.get_height() * scale) > max_pixels:
                    raise TooLarge("trang PDF vượt giới hạn số điểm ảnh")
                text, conf = ocr(page.render(scale=scale).to_pil())
                pages.append(PageText(i + 1, text, "ocr", conf))
            else:
                text, notes = _clean_pdf_page(text)
                footnotes += notes
                pages.append(PageText(i + 1, text, "text"))
    except pdfium.PdfiumError as exc:
        raise UnsupportedFile("Không đọc được trang PDF.") from exc
    finally:
        doc.close()
    if footnotes and pages:  # giữ chú thích, nhưng dồn về cuối để không cắt ngang câu
        last = pages[-1]
        last.text = (last.text + "\n\nChú thích:\n" + "\n".join(footnotes)).strip()
    return pages


def _clean_pdf_page(text: str) -> tuple[str, list[str]]:
    """Bỏ dòng số trang ở đầu/cuối trang; tách chú thích cuối trang ra riêng."""
    lines = text.split("\n")
    while lines and (not lines[0].strip() or _PAGE_NO.match(lines[0])):
        lines.pop(0)
    while lines and (not lines[-1].strip() or _PAGE_NO.match(lines[-1])):
        lines.pop()
    notes: list[str] = []
    # Chú thích có thể xuống dòng; quét ngược đến dòng bắt đầu bằng số.
    i = len(lines)
    block: list[str] = []
    while i > 0 and len(block) < 6:
        line = lines[i - 1]
        block.insert(0, line)
        i -= 1
        if _FOOTNOTE.match(line):
            notes = block[:] + notes
            lines = lines[:i]
            block = []
    # Ghép số có chú thích tương ứng dưới dạng [n].
    marks = {n.split()[0] for n in notes if _FOOTNOTE.match(n)}
    out: list[str] = []
    for line in lines:
        if line.strip() in marks and out:
            out[-1] = f"{out[-1]} [{line.strip()}]"
        else:
            out.append(line)
    return "\n".join(out).strip(), notes


def _image_pages(data: bytes, ocr: OcrEngine, max_pixels: int | None) -> list[PageText]:
    pages = []
    with Image.open(io.BytesIO(data)) as im:
        if getattr(im, "n_frames", 1) > MAX_PAGES:
            raise TooLarge(f"ảnh có hơn {MAX_PAGES} khung")
        for i, frame in enumerate(ImageSequence.Iterator(im), 1):
            if max_pixels and frame.width * frame.height > max_pixels:
                raise TooLarge("ảnh vượt giới hạn số điểm ảnh")
            text, conf = ocr(frame)
            pages.append(PageText(i, text, "ocr", conf))
    return pages


def _docx_pages(data: bytes) -> list[PageText]:
    import docx  # python-docx; chỉ cần khi gặp .docx

    try:
        document = docx.Document(io.BytesIO(data))
    except KeyError:
        # Chuẩn hóa tên mục ZIP của DOCX Công báo khi cần.
        document = docx.Document(io.BytesIO(_fix_zip_names(data)))
    blocks = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            blocks.append(" | ".join(cell.text for cell in row.cells))
    return [PageText(1, _normalize("\n".join(blocks)), "docx")]


def _fix_zip_names(data: bytes) -> bytes:
    """Chép lại zip, đổi "\\" trong tên mục thành "/" (thư viện chuẩn)."""
    import zipfile

    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            dst.writestr(info.filename.replace("\\", "/"), src.read(info.filename))
    return out.getvalue()


def _plain_pages(data: bytes) -> list[PageText]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = data.decode("cp1258")
        except UnicodeDecodeError:
            text = data.decode("latin-1")  # luôn giải mã được
    return [PageText(1, _normalize(text), "plain")]


def _check_magic(data: bytes, magic: bytes, suffix: str) -> None:
    if not data.startswith(magic):
        raise UnsupportedFile(f"nội dung tệp không khớp định dạng {suffix}")


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n")
    text = text.replace("￾", "-\n")
    return "\n".join(line.rstrip() for line in text.split("\n")).strip()
