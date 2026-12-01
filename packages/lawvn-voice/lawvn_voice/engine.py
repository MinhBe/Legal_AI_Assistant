"""PhoWhisper CPU offline; model nạp lười và được thu hồi sau 600 giây rảnh."""
import os
from pathlib import Path
from threading import Lock, Timer

from ._audio import AUDIO_LIMIT, MAX_SECONDS, RATE, AudioInputError, audio_type, bounded_pcm

DEFAULT_MODEL = r'E:\LawVN-Lab\models\phowhisper-small-ct2'
SESSION = Lock()  # Router giữ khóa này cho cả phiên, kể cả giữa các lần giải mã.
_LOCK = Lock()  # Bảo vệ cache và cả generator giải mã của faster-whisper.
_MODELS = {}


class AsrBusy(RuntimeError):
    pass


def _load_model(name):
    from faster_whisper import WhisperModel

    return WhisperModel(name, device='cpu', compute_type='int8', cpu_threads=4, num_workers=1,
                        local_files_only=True)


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


def _decode(pcm, name, lang, beam_size):
    """Giải mã dưới _LOCK; adapter chat cũ dùng chung cache và khóa."""
    import numpy as np

    audio = np.frombuffer(pcm, dtype='<i2').astype('float32') / 32768
    model = _model(name)
    try:
        segments, info = model.transcribe(audio, language=lang, vad_filter=True, beam_size=beam_size)
        segments = list(segments)
    finally:
        _mark_idle(name)
    text = ' '.join(seg.text.strip() for seg in segments if seg.text.strip())
    return text, {'language': info.language, 'model': Path(name).name, 'asr_quality': {
        'language_probability': float(info.language_probability),
        'avg_logprob': sum(float(s.avg_logprob) for s in segments) / len(segments) if segments else None,
        'no_speech_prob': max((float(s.no_speech_prob) for s in segments), default=None),
        'segment_count': len(segments),
    }}


def _vi(pcm, beam_size):
    with _LOCK:
        return _decode(pcm, os.getenv('LAWVN_VOICE_MODEL') or DEFAULT_MODEL, 'vi', beam_size)


def _file_pcm(data, mime):
    if len(data) > AUDIO_LIMIT:
        raise AudioInputError('Âm thanh vượt 15 MiB.')
    container, mime = audio_type(data, mime)
    return bounded_pcm(data, container=container, max_seconds=MAX_SECONDS), mime


def transcribe_file(data: bytes, mime: str) -> tuple[str, dict]:
    if not SESSION.acquire(blocking=False):
        raise AsrBusy
    try:
        pcm, mime = _file_pcm(data, mime)
        text, info = _vi(pcm, 2)
        return text, {**info, 'language': 'vi', 'mime': mime, 'duration_s': round(len(pcm) / (2 * RATE), 3)}
    finally:
        SESSION.release()


def transcribe_pcm(pcm: bytes, beam_size: int) -> str:
    """Mẫu PCM mono int16 little-endian ở 16 kHz."""
    return _vi(pcm, beam_size)[0]
