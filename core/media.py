import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple
from config import FFMPEG


class MediaInfo(NamedTuple):
    """一次探测拿全的媒体信息。"""

    duration: float
    has_video: bool
    has_audio: bool


def fmt_time(t: float) -> str:
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


def run_media_command(cmd, **kwargs):
    # pythonw has no parent console. Without this flag Windows creates one for FFmpeg.
    return subprocess.run(cmd, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), **kwargs)


def _run_ffmpeg(cmd: list, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return run_media_command(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        cwd=cwd,
    )


@lru_cache(maxsize=256)
def _probe_cached(path: Path, size: int, modified_ns: int) -> MediaInfo:
    """一次 FFmpeg 调用同时拿到时长、视频流、音频流。"""
    res = _run_ffmpeg([FFMPEG, "-i", str(path)])
    text = res.stderr or ""
    match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    duration = 0.0
    if match:
        hours, minutes, seconds = int(match.group(1)), int(match.group(2)), float(match.group(3))
        duration = hours * 3600 + minutes * 60 + seconds
    return MediaInfo(duration, "Video:" in text, "Audio:" in text)


def probe(path: Path) -> MediaInfo:
    """读媒体信息：时长、是否有画面、是否有声音。按大小与修改时间缓存。

    以前 probe_duration 与 has_video_stream 各起一次 FFmpeg 进程，
    切片时还要再问一次有没有画面 —— 一段素材能起十几个进程。
    """
    stat = path.stat()
    return _probe_cached(path, stat.st_size, stat.st_mtime_ns)


def probe_duration(path: Path) -> float:
    """用 FFmpeg 读取媒体总时长（秒），读取失败返回 0.0"""
    return probe(path).duration


def has_video_stream(path: Path) -> bool:
    """探测文件里是否含视频流。纯音频返回 False"""
    return probe(path).has_video


def extract_audio(input_path: Path, output_path: Path) -> bool:
    """提取 16kHz 单声道 WAV 音轨"""
    cmd = [
        FFMPEG,
        "-i", str(input_path),
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-acodec", "pcm_s16le",
        "-y",
        str(output_path),
    ]
    return _run_ffmpeg(cmd).returncode == 0


def cut_highlight(input_path: Path, output_path: Path, start: float, end: float,
                  ass: Path | None = None, video: bool | None = None) -> bool:
    """按时间戳切出高光片段。

    有视频流 -> 重编码，切点精确到 0.1 秒，并加 faststart 便于网页边下边播；
    纯音频   -> 直接复制流，速度快，音频帧粒度小，切点同样准确。
    给 ass 时把卡拉OK字幕烧录进画面（纯音频无画面，忽略）。
    """
    duration = max(1.0, end - start)

    if video is None:
        video = has_video_stream(input_path)
    if video:
        codec_args = [
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "21",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
        ]
        if ass is not None:
            # 盘符冒号会被 ass 滤镜当成选项分隔符，两层转义极易错；
            # 切到字幕所在目录只传文件名，绕开整个转义问题
            codec_args += ["-vf", f"ass={ass.name}"]
    else:
        codec_args = ["-c", "copy"]

    cmd = [
        FFMPEG,
        "-ss", f"{start:.2f}",
        "-i", str(input_path),
        "-t", f"{duration:.2f}",
    ] + codec_args + [
        "-avoid_negative_ts", "1",
        "-y",
        str(output_path),
    ]

    return _run_ffmpeg(cmd, cwd=ass.parent if ass is not None else None).returncode == 0


def waveform_peaks(path: Path, start: float = 0.0, end: float | None = None,
                   buckets: int = 240) -> list[float] | None:
    """取一段音频的归一化峰值，供前端画真实波形。

    直接解码源文件的一段 PCM，不依赖中间音轨缓存，
    这样剪辑室里拖动选区也能实时出波形。解码失败返回 None。
    """
    import numpy as np

    cmd = [FFMPEG, "-v", "error"]
    if start:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(path)]
    if end is not None:
        cmd += ["-t", f"{max(0.0, end - start):.3f}"]
    cmd += ["-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "pipe:1"]
    pcm = run_media_command(cmd, capture_output=True)
    if pcm.returncode:
        return None
    samples = np.frombuffer(pcm.stdout, dtype="<i2").astype(float)
    if not len(samples):
        return [0.0] * buckets
    peaks = [float(np.max(np.abs(x))) if len(x) else 0 for x in np.array_split(samples, buckets)]
    scale = max(peaks) or 1
    return [round(p / scale, 3) for p in peaks]
