"""R1 本地素材主流程。

R1 只负责把一份本地音视频变成带时间戳的候选片段结果。
任务感知的语义排序属于 R2，因此这里保留候选生成和稳定的数据边界。
"""
from __future__ import annotations

import argparse
import hashlib
import json
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from config import BASE_DIR, MEDIA_DIR, setup_env
from core.language import is_sentence_end
from core.media import extract_audio, probe
from core.transcribe import transcribe_audio, transcript_cache_path
from rebuild.contract import TaskRequest


@lru_cache(maxsize=128)
def _source_digest(source: Path, size: int, modified_ns: int, inode: int) -> str:
    with source.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _cache_dir(source: Path) -> Path:
    stat = source.stat()
    digest = _source_digest(source, stat.st_size, stat.st_mtime_ns, stat.st_ino)
    # 沿用现有稳定缓存目录，R1 可以直接复用已经完成的转写结果。
    directory = BASE_DIR / ".local" / "cache" / digest
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def build_candidates(segments: list[dict], target: int) -> list[dict]:
    """Keep every transcript segment available for downstream semantic ranking."""
    candidates = []
    first = 0
    for index, segment in enumerate(segments):
        start = segments[first]["start"]
        end = segment["end"]
        last = index + 1 == len(segments)
        if not last:
            fits_next = segments[index + 1]["end"] - start <= target
            if fits_next and (end - start < target * 0.75 or not is_sentence_end(segment["text"])):
                continue
        group = segments[first:index + 1]
        candidates.append({
            "id": len(candidates), "start": start, "end": end,
            "duration": round(end - start, 2),
            "text": " ".join(item["text"].strip() for item in group),
            "evidence_sentence_ids": list(range(first, index + 1)),
        })
        first = index + 1
    return candidates


def run_r1(
    request: TaskRequest,
    *,
    model_size: str = "small",
    language: str = "zh",
    source_path: Path | None = None,
) -> dict:
    """执行 R1 本地素材流程并返回可 JSON 序列化结果。"""
    setup_env()
    source = source_path or Path(request.source).expanduser().resolve()
    if not source.is_file():
        candidate = (MEDIA_DIR / request.source).resolve()
        if candidate.is_file():
            source = candidate
    if not source.is_file():
        raise FileNotFoundError(f"找不到本地素材：{request.source}")

    cache = _cache_dir(source)
    wav_path = cache / "audio.wav"
    transcript_path = transcript_cache_path(cache, model_size, language)

    if not wav_path.exists():
        temporary = cache / f"{uuid4().hex}.wav"
        try:
            if not extract_audio(source, temporary):
                raise ValueError("音轨提取失败，请检查媒体格式")
            temporary.replace(wav_path)
        finally:
            temporary.unlink(missing_ok=True)

    segments = transcribe_audio(
        wav_path,
        transcript_path,
        model_size=model_size,
        language=language,
    )
    if not segments:
        raise ValueError("没有识别到语音内容")

    # 一次 FFmpeg 探测同时拿到时长与有没有画面，别分两次问
    info = probe(source)
    return {
        "version": "r1",
        "status": "candidates_ready",
        "stages": ["audio_ready", "transcript_ready", "candidates_ready"],
        "filename": source.name,
        "is_video": info.has_video,
        "duration": info.duration,
        "request": request.model_dump() if hasattr(request, "model_dump") else request.dict(),
        "segments": [
            {"id": index, **segment}
            for index, segment in enumerate(segments)
        ],
        "candidates": build_candidates(segments, request.clip_target),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="运行 AuraClip R1 本地候选片段流程")
    parser.add_argument("source", help="media/ 下的文件名或本地媒体路径")
    parser.add_argument("--topic", default="内容重点")
    parser.add_argument("--purpose", default="evidence", choices=["opening", "evidence", "turning_point", "closing"])
    parser.add_argument("--context", default="")
    parser.add_argument("--output", type=Path, help="UTF-8 JSON")
    parser.add_argument("--model", default="small", choices=["tiny", "base", "small", "medium"])
    parser.add_argument("--language", default="zh", choices=["zh", "en", "auto"])
    args = parser.parse_args()
    request = TaskRequest(source=args.source, topic=args.topic, purpose=args.purpose, context=args.context)
    result = json.dumps(run_r1(request, model_size=args.model, language=args.language), ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(result, encoding="utf-8")
    else:
        print(result)


if __name__ == "__main__":
    main()
