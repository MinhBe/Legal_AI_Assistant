"""PP-OCRv5 + VietOCR ONNX, trích từ backend/app/agentic_demo/ocr.py."""
import io
import json
import logging
import os
from functools import cache
from math import ceil
from pathlib import Path
from unicodedata import normalize

DET = ('PaddlePaddle/PP-OCRv5_mobile_det_onnx', 'e6f4fa85f00e168c862bc462aebca69eef9b3d3d')
REC = ('vemines/vietocr-onnx', '049d43e7ba75961d51ab8acad13901f93b08c859')
FORMATS = {'.png': 'PNG', '.jpg': 'JPEG', '.jpeg': 'JPEG', '.webp': 'WEBP',
           '.tif': 'TIFF', '.tiff': 'TIFF', '.pdf': 'PDF'}
MAX_PIXELS = 12_000_000
MAX_PAGES = 10


class BadMedia(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _line_boxes(boxes):
    import numpy as np

    boxes = np.asarray(boxes, dtype=np.float32)
    edges = boxes[:, 1] - boxes[:, 0] + boxes[:, 2] - boxes[:, 3]
    longest = np.argsort(edges[:, 0])[-max(1, len(boxes) // 3):]
    angle = np.clip(np.median(np.arctan2(edges[longest, 1], edges[longest, 0])), -0.26, 0.26)
    transform = np.array([[np.cos(angle), -np.sin(angle)], [np.sin(angle), np.cos(angle)]], dtype=np.float32)
    aligned = boxes @ transform
    rects = [(*box.min(axis=0), *box.max(axis=0)) for box in aligned]
    rows = []
    for rect in sorted(rects, key=lambda r: (r[1] + r[3], r[0])):
        center = (rect[1] + rect[3]) / 2
        if rows and abs(center - rows[-1][0]) <= (rect[3] - rect[1]) * 0.5:
            rows[-1][1].append(rect)
        else:
            rows.append((center, [rect]))

    for _, row in rows:
        groups = []
        for x1, y1, x2, y2 in sorted(row):
            if groups and x1 - groups[-1][2] <= y2 - y1:
                last = groups[-1]
                last[1:] = min(last[1], y1), max(last[2], x2), max(last[3], y2)
            else:
                groups.append([x1, y1, x2, y2])
        for x1, y1, x2, y2 in groups:
            if x2 - x1 >= 2 and y2 - y1 >= 2:
                yield np.array([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype=np.float32) @ transform.T


class _VietOCR:
    def __init__(self, detector, encoder, decoder, vocab):
        self.detector = detector
        self.encoder = encoder
        self.decoder = decoder
        self.vocab = vocab

    def line(self, img):
        import numpy as np
        from PIL import Image

        width = min(512, max(32, ceil(int(32 * img.width / img.height) / 10) * 10))
        scaled = img.convert('RGB').resize((width, 32), Image.Resampling.LANCZOS)
        tensor = np.asarray(scaled, dtype=np.float32).transpose(2, 0, 1)[None] / 255
        memory, = self.encoder.run(None, {'img': tensor})
        ids = [1]  # PAD=0, SOS=1, EOS=2, MASK=3.
        for _ in range(128):
            logits, = self.decoder.run(None, {'tgt': np.asarray(ids, dtype=np.int64)[:, None], 'memory': memory})
            idx = int(logits[0, -1].argmax())
            if idx == 2:
                break
            ids.append(idx)
        return ''.join(self.vocab[idx - 4] for idx in ids if idx >= 4)

    def __call__(self, img):
        import numpy as np
        from PIL import Image

        bgr = np.asarray(img.convert('RGB'))[:, :, ::-1].copy()
        boxes, _ = self.detector(bgr, use_cls=False, use_rec=False)
        if not boxes:
            return ''
        crops = self.detector.get_crop_img_list(bgr, list(_line_boxes(boxes)))
        return '\n'.join(filter(None, (self.line(Image.fromarray(crop[:, :, ::-1])) for crop in crops)))


@cache
def _engine():
    import cv2
    import onnxruntime as ort
    from huggingface_hub import hf_hub_download
    from rapidocr_onnxruntime import RapidOCR

    def artifact(model, name):
        return hf_hub_download(model[0], name, revision=model[1], token=False)

    cv2.setNumThreads(2)
    detector = RapidOCR(det_model_path=artifact(DET, 'inference.onnx'), intra_op_num_threads=2,
                        inter_op_num_threads=1, use_cls=False, use_rec=False)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.inter_op_num_threads = 1
    artifact(REC, 'vgg_encoder.onnx.data')

    cpu, cuda = 'CPUExecutionProvider', 'CUDAExecutionProvider'
    use_cuda = os.getenv('OCR_DEVICE') == 'cuda'
    models = [artifact(REC, name) for name in ('vgg_encoder.onnx', 'vgg_decoder.onnx')]

    def sessions(providers):
        return [ort.InferenceSession(path, options, providers=providers) for path in models]

    pair = None
    if use_cuda and cuda in ort.get_available_providers():
        try:
            ort.preload_dlls(directory='')  # use the CUDA 12/cuDNN 9 wheels, not Kaggle's torch ABI
            candidate = sessions([cuda, cpu])
            if all(cuda in session.get_providers() for session in candidate):
                pair = candidate
        except Exception as exc:  # noqa: BLE001 — fall back without leaking SDK diagnostics
            logging.getLogger('uvicorn.error').warning('LAWVN_OCR_CUDA_UNAVAILABLE %s', type(exc).__name__)
    if pair is None:
        pair = sessions([cpu])
    if use_cuda:
        logging.getLogger('uvicorn.error').info('LAWVN_OCR_PROVIDER %s', pair[0].get_providers()[0])
    vocab = json.loads(Path(artifact(REC, 'vocab.json')).read_text(encoding='utf-8'))
    return _VietOCR(detector, *pair, vocab)


def _read_pdf(data):
    import pypdfium2 as pdfium

    texts = []
    try:
        with pdfium.PdfDocument(data) as pdf:
            pages = len(pdf)
            if not 1 <= pages <= MAX_PAGES:
                raise BadMedia(413 if pages else 422, 'PDF phải có từ 1 đến 10 trang.')
            for page_num in range(pages):
                page = pdf[page_num]
                try:
                    width, height = page.get_size()
                    scale = 150 / 72
                    if width <= 0 or height <= 0 or ceil(width * scale) * ceil(height * scale) > MAX_PIXELS:
                        raise BadMedia(413, 'Kích thước trang PDF vượt giới hạn.')
                    bitmap = page.render(scale=scale)
                    try:
                        texts.append(_engine()(bitmap.to_pil()))
                    finally:
                        bitmap.close()
                finally:
                    page.close()
    except pdfium.PdfiumError:
        raise BadMedia(422, 'Không đọc được PDF scan.') from None
    return '\n\n'.join(texts), pages


def _read_image(data, format_name):
    from PIL import Image, ImageOps

    try:
        with Image.open(io.BytesIO(data), formats=[format_name]) as image:
            if image.width * image.height > MAX_PIXELS:
                raise BadMedia(413, 'Kích thước ảnh vượt giới hạn.')
            if getattr(image, 'n_frames', 1) != 1:
                raise BadMedia(422, 'Chỉ nhận ảnh có một khung/trang.')
            return ImageOps.exif_transpose(image).convert('RGB')
    except Image.DecompressionBombError:
        raise BadMedia(413, 'Kích thước ảnh vượt giới hạn.') from None
    except (OSError, ValueError, SyntaxError):
        raise BadMedia(422, 'Không đọc được ảnh theo định dạng đã chọn.') from None


def read_document(data, suffix):
    if suffix == '.pdf':
        text, pages = _read_pdf(data)
    else:
        image = _read_image(data, FORMATS[suffix])
        text, pages = _engine()(image), 1
    return normalize('NFC', text), pages
