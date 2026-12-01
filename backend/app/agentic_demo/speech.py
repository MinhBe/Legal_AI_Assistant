"""Chép lời CPU trong máy; giới hạn âm thanh trước khi nạp model."""
import os
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock

from app.audio.convert import ConversionError, bounded_wav
from app.audio.transcribe import _read_wav

from .media import AUDIO_LIMIT, AudioInputError, audio_type

_LOCK = Lock()


@cache
def _model():
    from faster_whisper import WhisperModel

    # Có thể thay bằng thư mục PhoWhisper đã chuyển sang CTranslate2.
    name = os.getenv('DEMO_ASR_MODEL', 'small')
    return WhisperModel(name, device='cpu', compute_type='int8', cpu_threads=4, num_workers=1), name


def transcribe(data: bytes, mime: str) -> tuple[str, dict]:
    if len(data) > AUDIO_LIMIT:
        raise AudioInputError('Âm thanh vượt 15 MiB.')
    container, mime = audio_type(data, mime)
    with _LOCK, TemporaryDirectory(prefix='lawvn-voice-') as tmp:
        wav = Path(tmp) / 'speech.wav'
        try:
            seconds = bounded_wav(data, wav, container=container, max_seconds=120)
        except ConversionError as exc:
            raise AudioInputError(str(exc)) from None
        audio = _read_wav(wav)
        model, name = _model()
        language = os.getenv('DEMO_ASR_LANGUAGE', 'vi')
        if 'phowhisper' in name.casefold():
            language = 'vi'  # PhoWhisper chỉ nhận dạng tiếng Việt; không dò ngôn ngữ.
        elif language == 'auto':
            language = None
        elif language == 'vi' and model.model.is_multilingual:
            detected, confidence, _ = model.detect_language(audio=audio, vad_filter=True)
            if detected != 'vi' and confidence >= 0.75:
                language = None  # Tín hiệu không giống tiếng Việt; cho Whisper tự phát hiện.
        segments, info = model.transcribe(audio, language=language, vad_filter=True, beam_size=2)
        segments = list(segments)  # faster-whisper giải mã lười; chỉ duyệt generator một lần.
    text = ' '.join(seg.text.strip() for seg in segments if seg.text.strip())
    quality = {
        'language_probability': float(info.language_probability),
        'avg_logprob': sum(float(s.avg_logprob) for s in segments) / len(segments) if segments else None,
        'no_speech_prob': max((float(s.no_speech_prob) for s in segments), default=None),
        'segment_count': len(segments),
    }
    return text, {'mime': mime, 'duration_s': round(seconds, 3), 'language': info.language,
                  'model': Path(name).name, 'asr_quality': quality}
