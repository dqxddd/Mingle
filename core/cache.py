"""本地缓存治理。

缓存有三类，重建成本差着数量级：

- 转写文本（.local/cache/*/*.json）：跑一遍 Whisper 才拿得到，最贵，必须留；
- 音轨缓存（.local/cache/*/audio.wav）：重抽只要几秒 ffmpeg，最便宜；
- 试听片段（.local/clip-previews）：剪辑室里用完即弃；
- 播报音频（.local/broadcasts/*.wav）：同样用完即弃。

所以淘汰顺序是 试听片段 → 音轨 → 转写文本，容量超了按最旧的先丢。
以前没有淘汰策略，.local/cache 一路涨到 400MB 以上，而且「清理缓存」
会把最贵的转写和最便宜的音轨一起删掉，等于逼用户重跑一遍转写。
"""
from __future__ import annotations

from pathlib import Path

from config import BASE_DIR

LOCAL_DIR = BASE_DIR / ".local"
CACHE_DIR = LOCAL_DIR / "cache"
PREVIEW_DIR = LOCAL_DIR / "clip-previews"
BROADCAST_DIR = LOCAL_DIR / "broadcasts"

# 各类缓存的容量上限
WAV_CAP_BYTES = 2 * 1024 ** 3
PREVIEW_CAP_BYTES = 512 * 1024 ** 2
BROADCAST_CAP_BYTES = 512 * 1024 ** 2

GROUPS = {
    "转写文本": (CACHE_DIR, (".json",)),
    "音轨缓存": (CACHE_DIR, (".wav",)),
    "试听片段": (PREVIEW_DIR, (".mp4", ".m4a")),
    "播报音频": (BROADCAST_DIR, (".wav",)),
}


def _files(root: Path, suffixes: tuple[str, ...]) -> list[Path]:
    if not root.is_dir():
        return []
    return [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in suffixes]


def group_files(label: str) -> list[Path]:
    root, suffixes = GROUPS[label]
    return _files(root, suffixes)


def usage() -> dict:
    """各类缓存的占用情况，供 /api/storage 展示。"""
    detail = {}
    total = 0
    for label in GROUPS:
        paths = group_files(label)
        size = sum(p.stat().st_size for p in paths)
        total += size
        detail[label] = {"files": len(paths), "bytes": size}
    return {"total_bytes": total, "groups": detail}


def _prune_group(label: str, cap: int) -> int:
    """把这一类压到上限以内，超了就从最旧的开始删。返回删除的字节数。"""
    paths = group_files(label)
    if not paths:
        return 0
    total = sum(p.stat().st_size for p in paths)
    if total <= cap:
        return 0
    paths.sort(key=lambda p: p.stat().st_mtime)
    removed = 0
    for path in paths:
        if total <= cap:
            break
        try:
            size = path.stat().st_size
            path.unlink()
        except OSError:
            continue
        total -= size
        removed += size
    return removed


def prune(keep_transcripts: bool = True) -> dict:
    """按容量上限淘汰缓存，返回各类释放了多少字节。

    keep_transcripts=True 时保留转写文本 —— 它重建成本最高，
    用户点一次「清理缓存」不该逼自己重跑一遍转写。
    """
    freed = {}
    for label, cap in (("试听片段", PREVIEW_CAP_BYTES),
                       ("播报音频", BROADCAST_CAP_BYTES),
                       ("音轨缓存", WAV_CAP_BYTES)):
        freed[label] = _prune_group(label, cap)
    if keep_transcripts:
        freed["转写文本"] = 0
    else:
        freed["转写文本"] = _prune_group("转写文本", 0)
    return freed


def clear(keep_transcripts: bool = True) -> dict:
    """清空缓存（保留转写文本），返回释放的字节数。"""
    freed = {}
    for label in GROUPS:
        if label == "转写文本" and keep_transcripts:
            freed[label] = 0
            continue
        size = 0
        for path in group_files(label):
            try:
                size += path.stat().st_size
                path.unlink()
            except OSError:
                continue
        freed[label] = size
    return freed
