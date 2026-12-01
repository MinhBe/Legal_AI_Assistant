"""Tái dùng bộ trích xuất tài liệu; chỉ nạp OCR khi thực sự có trang scan."""
import json
from functools import cache
from math import ceil
from pathlib import Path
from threading import Lock, Timer
from unicodedata import normalize

from app.upload.extract import extract

from .media import MAX_PIXELS, document_type

_LOCK = Lock()  # PDFium và một phiên OCR dùng lần lượt.
_IDLE_SECONDS = 600
_idle_timer: Timer | None = None
DET = ('PaddlePaddle/PP-OCRv5_mobile_det_onnx', 'e6f4fa85f00e168c862bc462aebca69eef9b3d3d')
REC = ('vemines/vietocr-onnx', '049d43e7ba75961d51ab8acad13901f93b08c859')
MODEL = 'PP-OCRv5 mobile det + VietOCR VGG Transformer (ONNX CPU)'


def _line_boxes(boxes):
    """Ghép các mảnh gần nhau cùng dòng, sau khi chiếu theo góc nghiêng của trang."""
    import numpy as np

    boxes = np.asarray(boxes, dtype=np.float32)
    edges = boxes[:, 1] - boxes[:, 0] + boxes[:, 2] - boxes[:, 3]
    # Cạnh dài ít nhiễu hơn cạnh trên của một từ ngắn.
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
            if groups and x1 - groups[-1][2] <= 1.0 * (y2 - y1):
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
        ids = [1]  # VietOCR: PAD=0, SOS=1, EOS=2, MASK=3, ký tự bắt đầu từ 4.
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
    artifact(REC, 'vgg_encoder.onnx.data')  # dữ liệu ngoài phải nằm cạnh graph trong cùng snapshot.

    def session(name):
        return ort.InferenceSession(artifact(REC, name), options, providers=['CPUExecutionProvider'])

    vocab = json.loads(Path(artifact(REC, 'vocab.json')).read_text(encoding='utf-8'))
    return _VietOCR(detector, session('vgg_encoder.onnx'), session('vgg_decoder.onnx'), vocab)


def _arm_idle_timer():
    """Gọi dưới _LOCK sau OCR; timer hết hạn không dọn phiên đang xử lý."""
    global _idle_timer

    def expire():
        global _idle_timer
        with _LOCK:
            if _idle_timer is timer:
                _engine.cache_clear()
                _idle_timer = None

    if _idle_timer is not None:
        _idle_timer.cancel()
    timer = Timer(_IDLE_SECONDS, expire)
    timer.daemon = True
    _idle_timer = timer
    timer.start()


def _image(img):
    try:
        return normalize('NFC', _engine()(img)), None
    except Exception as exc:
        raise RuntimeError('Không khởi động hoặc chạy được OCR.') from exc
    finally:
        if _engine.cache_info().currsize:
            _arm_idle_timer()


def read_document(data: bytes, claimed: str) -> tuple[str, dict]:
    suffix, mime = document_type(data, claimed)
    with _LOCK:
        result = extract(data, f'document{suffix}', ocr=_image, min_text_chars=1, max_pixels=MAX_PIXELS)
    return result.text, {'mime': mime, 'pages': len(result.pages), 'ocr_pages': result.ocr_pages,
                         'model': MODEL if result.ocr_pages else 'text extraction',
                         'confidence': result.mean_conf}
