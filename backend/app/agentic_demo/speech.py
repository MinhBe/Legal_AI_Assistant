"""Adapter ASR cũ cho chat audio và bench; dictation dùng tiếng Việt cố định."""
import os
from pathlib import Path

import numpy as np
from lawvn_voice import engine
from lawvn_voice.engine import AsrBusy as AsrBusy

from .media import AUDIO_LIMIT as AUDIO_LIMIT

PHOWHISPER = Path(engine.DEFAULT_MODEL)


def _vi_model():
    return os.getenv('DEMO_ASR_MODEL_VI') or (str(PHOWHISPER) if PHOWHISPER.is_dir() else 'small')


def warm_model(name):
    """Bench offline: tách thời gian nạp khỏi thời gian chép lời."""
    with engine._LOCK:
        engine._model(name)
        engine._mark_idle(name)


def transcribe(data: bytes, mime: str, lang: str = 'vi') -> tuple[str, dict]:
    if not engine.SESSION.acquire(blocking=False):
        raise AsrBusy
    try:
        pcm, mime = engine._file_pcm(data, mime)
        with engine._LOCK:
            if lang == 'auto':
                lang = 'vi'
                if 'small' in engine._MODELS:
                    try:
                        audio = np.frombuffer(pcm, dtype='<i2').astype('float32') / 32768
                        lang, _, _ = engine._MODELS['small'][0].detect_language(audio=audio, vad_filter=True)
                    finally:
                        engine._mark_idle('small')
            name = _vi_model() if lang == 'vi' else os.getenv('DEMO_ASR_MODEL_OTHER') or 'small'
            if 'phowhisper' in name.casefold():
                lang = 'vi'
            text, info = engine._decode(pcm, name, lang, 2)
        return text, {**info, 'mime': mime, 'duration_s': round(len(pcm) / (2 * engine.RATE), 3)}
    finally:
        engine.SESSION.release()
