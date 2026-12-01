"""Tái dùng bộ trích xuất tài liệu; chỉ nạp OCR khi thực sự có trang scan."""
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from unicodedata import normalize

from app.upload.extract import extract

from .media import MAX_PIXELS, document_type

_LOCK = Lock()  # PDFium và một phiên OCR dùng lần lượt.
DET = ('PaddlePaddle/PP-OCRv5_mobile_det_onnx', 'e6f4fa85f00e168c862bc462aebca69eef9b3d3d')
REC = ('PaddlePaddle/latin_PP-OCRv5_mobile_rec_onnx', '89d3a50e2c27e2e7cceeab0e944c25c807d5db4f')
MODEL = 'PP-OCRv5 mobile det + latin mobile rec (ONNX)'


@cache
def _engine():
    import cv2
    import yaml
    from huggingface_hub import hf_hub_download
    from rapidocr_onnxruntime import RapidOCR
    from rapidocr_onnxruntime.main import DEFAULT_CFG_PATH

    def artifact(model, name):
        return hf_hub_download(model[0], name, revision=model[1], token=False)

    model_cfg = yaml.safe_load(Path(artifact(REC, 'inference.yml')).read_text(encoding='utf-8'))
    config = yaml.safe_load(Path(DEFAULT_CFG_PATH).read_text(encoding='utf-8'))
    config['Rec']['rec_img_shape'] = next(op['RecResizeImg']['image_shape'] for op in
                                          model_cfg['PreProcess']['transform_ops'] if 'RecResizeImg' in op)
    cv2.setNumThreads(2)
    with TemporaryDirectory(prefix='lawvn-ocr-') as tmp:
        keys = Path(tmp) / 'latin.txt'
        keys.write_text('\n'.join(model_cfg['PostProcess']['character_dict']) + '\n', encoding='utf-8')
        config['Rec']['rec_keys_path'] = str(keys)
        path = Path(tmp) / 'rapid.yaml'
        path.write_text(yaml.safe_dump(config), encoding='utf-8')
        return RapidOCR(config_path=str(path), det_model_path=artifact(DET, 'inference.onnx'),
                        rec_model_path=artifact(REC, 'inference.onnx'),
                        intra_op_num_threads=2, inter_op_num_threads=1, use_cls=False)


def _image(img):
    import numpy as np

    try:
        rows, _ = _engine()(np.array(img.convert('RGB'))[:, :, ::-1].copy(), use_cls=False)
    except Exception as exc:
        raise RuntimeError('Không khởi động hoặc chạy được OCR.') from exc
    if not rows:
        return '', None
    return (normalize('NFC', '\n'.join(row[1] for row in rows)),
            round(sum(row[2] for row in rows) / len(rows), 4))


def read_document(data: bytes, claimed: str) -> tuple[str, dict]:
    suffix, mime = document_type(data, claimed)
    with _LOCK:
        result = extract(data, f'document{suffix}', ocr=_image, min_text_chars=1, max_pixels=MAX_PIXELS)
    return result.text, {'mime': mime, 'pages': len(result.pages), 'ocr_pages': result.ocr_pages,
                         'model': MODEL if result.ocr_pages else 'text extraction',
                         'confidence': result.mean_conf}
