"""Chép lời CPU offline; model dùng chung, nạp lười và thu hồi khi rảnh."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock, Timer

from app.audio.convert import ConversionError, bounded_wav
from app.audio.transcribe import _read_wav

from .media import AUDIO_LIMIT, AudioInputError, audio_type

PHOWHISPER = Path(r'E:\LawVN-Lab\models\phowhisper-small-ct2')
LANGUAGES = {'vi', 'en', 'auto'}
SESSION = Lock()  # Một phiên upload/chat/stream mỗi tiến trình.
_LOCK = Lock()  # Bảo vệ cache và không hủy model đang giải mã.
_MODELS = {}


class AsrBusy(RuntimeError):
    pass


def _load_model(name):
    from faster_whisper import WhisperModel

    return WhisperModel(name, device='cpu', compute_type='int8', cpu_threads=4, num_workers=1,
                        local_files_only=True)


def _vi_model():
    return os.getenv('DEMO_ASR_MODEL_VI') or (str(PHOWHISPER) if PHOWHISPER.is_dir() else 'small')


def _model(name):
    if name not in _MODELS:
        _MODELS[name] = (_load_model(name), None)
    return _MODELS[name][0]


def _mark_idle(name):
    model, previous = _MODELS[name]
    if previous is not None:
        previous.cancel()

    def expire():
        with _LOCK:
            if _MODELS.get(name, (None, None))[1] is timer:
                del _MODELS[name]

    timer = Timer(600, expire)
    timer.daemon = True
    _MODELS[name] = (model, timer)
    timer.start()


def warm_model(name):
    """Bench offline: tách thời gian nạp khỏi thời gian chép lời."""
    with _LOCK:
        _model(name)
        _mark_idle(name)


def _transcribe(audio, lang, beam_size):
    with _LOCK:
        if lang == 'auto':
            lang = 'vi'
            if 'small' in _MODELS:
                try:
                    lang, _, _ = _MODELS['small'][0].detect_language(audio=audio, vad_filter=True)
                finally:
                    _mark_idle('small')
        name = _vi_model() if lang == 'vi' else os.getenv('DEMO_ASR_MODEL_OTHER') or 'small'
        if 'phowhisper' in name.casefold():
            lang = 'vi'
        model = _model(name)
        try:
            segments, info = model.transcribe(audio, language=lang, vad_filter=True, beam_size=beam_size)
            segments = list(segments)  # faster-whisper giải mã lười trong vùng khóa.
        finally:
            _mark_idle(name)
    text = ' '.join(seg.text.strip() for seg in segments if seg.text.strip())
    quality = {
        'language_probability': float(info.language_probability),
        'avg_logprob': sum(float(s.avg_logprob) for s in segments) / len(segments) if segments else None,
        'no_speech_prob': max((float(s.no_speech_prob) for s in segments), default=None),
        'segment_count': len(segments),
    }
    return text, {'language': info.language, 'model': Path(name).name, 'asr_quality': quality}


def transcribe(data: bytes, mime: str, lang: str = 'vi') -> tuple[str, dict]:
    if len(data) > AUDIO_LIMIT:
        raise AudioInputError('Âm thanh vượt 15 MiB.')
    container, mime = audio_type(data, mime)
    if not SESSION.acquire(blocking=False):
        raise AsrBusy
    try:
        with TemporaryDirectory(prefix='lawvn-voice-') as tmp:
            wav = Path(tmp) / 'speech.wav'
            try:
                seconds = bounded_wav(data, wav, container=container, max_seconds=120)
            except ConversionError as exc:
                raise AudioInputError(str(exc)) from None
            text, info = _transcribe(_read_wav(wav), lang, 2)
        return text, {**info, 'mime': mime, 'duration_s': round(seconds, 3)}
    finally:
        SESSION.release()


def transcribe_pcm(pcm: bytes, lang: str, *, beam_size: int) -> str:
    """PCM 16 kHz little-endian; caller đã giữ SESSION trọn phiên."""
    import numpy as np

    audio = np.frombuffer(pcm, dtype='<i2').astype('float32') / 32768
    return _transcribe(audio, lang, beam_size)[0]
