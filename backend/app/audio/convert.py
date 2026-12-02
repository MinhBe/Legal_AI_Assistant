"""Tệp ghi âm/ghi hình -> wav 16 kHz một kênh, và đọc thời lượng (AU1).

ffmpeg/ffprobe chạy bằng subprocess (không qua shell) để không có chỗ cho chèn lệnh.
"""

from __future__ import annotations

import io
import subprocess
import wave
from pathlib import Path

#: ffmpeg giải mã nhanh hơn thời lượng thật nhiều lần; 2x + 60 s là rộng rãi
_TIMEOUT_PER_S = 2.0


class ConversionError(RuntimeError):
    """ffmpeg/ffprobe lỗi hoặc không có trên máy."""


def duration(path: Path) -> float | None:
    """Thời lượng tệp (giây) theo ffprobe; None nếu không đọc được."""
    try:
        proc = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True, timeout=60, check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise ConversionError(f"không đọc được thời lượng: {exc}") from exc
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return None


def to_wav(src: Path) -> Path:
    """Chuyển về wav 16 kHz một kênh (đúng thứ faster-whisper cần)."""
    src = Path(src)
    # đuôi khác .wav để tệp nguồn .wav không bị ghi đè lên chính nó
    out = src.with_name(f"{src.stem}-16k.wav")
    seconds = duration(src) or 0.0
    timeout = 60.0 + _TIMEOUT_PER_S * seconds
    try:
        proc = subprocess.run(
            ["ffmpeg", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(out)],
            capture_output=True, text=True, timeout=timeout, check=False,
        )
    except FileNotFoundError as exc:
        raise ConversionError("không tìm thấy ffmpeg") from exc
    except subprocess.TimeoutExpired as exc:
        raise ConversionError(f"ffmpeg chạy quá {int(timeout)} giây") from exc
    if proc.returncode != 0 or not out.exists():
        raise ConversionError(f"ffmpeg lỗi: {proc.stderr.strip()[-300:]}")
    return out


def bounded_wav(data: bytes, out: Path, *, container: str, max_seconds: int) -> float:
    """Dùng PyAV khi không có ffmpeg CLI; chặn theo mẫu PCM thực, kể cả WebM không có duration."""
    import av

    limit = max_seconds * 16000
    count = 0
    try:
        with av.open(io.BytesIO(data), format=container) as source, wave.open(str(out), "wb") as target:
            if not source.streams.audio or source.streams.video:
                raise ConversionError("Tệp phải chứa âm thanh, không kèm video.")
            stream = source.streams.audio[0]
            stream.codec_context.thread_count = 2
            resample = av.AudioResampler(format="s16", layout="mono", rate=16000)
            target.setparams((1, 2, 16000, 0, "NONE", ""))

            def write(frames):
                nonlocal count
                for frame in frames:
                    count += frame.samples
                    if count > limit:
                        raise ConversionError(f"Âm thanh vượt {max_seconds} giây.")
                    target.writeframesraw(bytes(frame.planes[0])[:frame.samples * 2])

            for frame in source.decode(stream):
                write(resample.resample(frame))
            write(resample.resample(None))
    except (av.FFmpegError, ValueError, EOFError) as exc:
        raise ConversionError("Không giải mã được âm thanh.") from exc
    if not count:
        raise ConversionError("Không có mẫu âm thanh.")
    return count / 16000
