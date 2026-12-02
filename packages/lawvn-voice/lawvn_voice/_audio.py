import io

AUDIO_LIMIT = 15 * 1024 * 1024
MAX_SECONDS = 120
RATE = 16000


class MediaTypeError(ValueError):
    """Định dạng không hỗ trợ hoặc sai MIME."""


class AudioInputError(ValueError):
    """Âm thanh không giải mã được hoặc quá dài."""


def _check_claim(claimed, actual):
    if claimed and claimed.split(';', 1)[0].strip().lower() not in {'application/octet-stream', *actual}:
        raise MediaTypeError('MIME khai báo không khớp nội dung tệp.')


def audio_type(data: bytes, claimed: str) -> tuple[str, str]:
    if data.startswith(b'RIFF') and data[8:12] == b'WAVE':
        kind, mime, aliases = 'wav', 'audio/wav', ('audio/x-wav', 'audio/wave')
    elif data.startswith(b'\x1a\x45\xdf\xa3') and b'webm' in data[:64]:
        kind, mime, aliases = 'matroska', 'audio/webm', ('video/webm',)
    elif data.startswith(b'OggS'):
        kind, mime, aliases = 'ogg', 'audio/ogg', ('application/ogg',)
    elif data.startswith(b'fLaC'):
        kind, mime, aliases = 'flac', 'audio/flac', ('audio/x-flac',)
    elif data[4:8] == b'ftyp':
        kind, mime, aliases = 'mov', 'audio/mp4', ('audio/x-m4a', 'video/mp4')
    elif data.startswith(b'ID3') or (len(data) >= 2 and data[0] == 255 and data[1] & 0xe0 == 0xe0 and data[1] & 0x06):
        kind, mime, aliases = 'mp3', 'audio/mpeg', ('audio/mp3',)
    else:
        raise MediaTypeError('Chỉ hỗ trợ âm thanh WAV, WebM, OGG, FLAC, M4A hoặc MP3.')
    _check_claim(claimed, (mime, *aliases))
    return kind, mime


def bounded_pcm(data: bytes, *, container: str, max_seconds: int) -> bytes:
    """Dùng PyAV khi không có ffmpeg CLI; chặn theo mẫu PCM thực, kể cả WebM không có duration."""
    import av

    limit = max_seconds * RATE
    count = 0
    pcm = bytearray()
    try:
        with av.open(io.BytesIO(data), format=container) as source:
            if not source.streams.audio or source.streams.video:
                raise AudioInputError("Tệp phải chứa âm thanh, không kèm video.")
            stream = source.streams.audio[0]
            stream.codec_context.thread_count = 2
            resample = av.AudioResampler(format="s16", layout="mono", rate=RATE)

            def write(frames):
                nonlocal count
                for frame in frames:
                    count += frame.samples
                    if count > limit:
                        raise AudioInputError(f"Âm thanh vượt {max_seconds} giây.")
                    pcm.extend(bytes(frame.planes[0])[:frame.samples * 2])

            for frame in source.decode(stream):
                write(resample.resample(frame))
            write(resample.resample(None))
    except AudioInputError:
        raise
    except (av.FFmpegError, ValueError, EOFError) as exc:
        raise AudioInputError("Không giải mã được âm thanh.") from exc
    if not count:
        raise AudioInputError("Không có mẫu âm thanh.")
    return bytes(pcm)
