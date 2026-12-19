"""导出层：卡拉OK字幕与打包。"""
from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path


def _ass_time(seconds: float) -> str:
    h, rem = divmod(round(seconds * 100), 360000)
    m, rem = divmod(rem, 6000)
    s, cs = divmod(rem, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Karaoke,Microsoft YaHei,52,&H0000D7FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2.5,0,2,60,60,48,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def ass_subtitles(result, clip):
    """卡拉OK字幕：\\kf 按词级时间戳逐词扫色；无 words 的旧转写退化为整行显示。"""
    lines = [ASS_HEADER]
    for seg in result["segments"]:
        a = max(clip["start"], seg["start"])
        b = min(clip["end"], seg["end"])
        if b <= a:
            continue
        words = [w for w in seg.get("words") or [] if w["end"] > a and w["start"] < b]
        if words:
            cjk = re.search(r"[一-鿿]", seg["text"])
            parts = []
            for w in words:
                cs = max(1, round((min(w["end"], b) - max(w["start"], a)) * 100))
                parts.append(f"{{\\kf{cs}}}{_ass_escape(w['word'])}" + ("" if cjk else " "))
            text = "".join(parts)
        else:
            text = _ass_escape(seg["text"])
        lines.append(f"Dialogue: 0,{_ass_time(a - clip['start'])},{_ass_time(b - clip['start'])},Karaoke,,0,0,0,,{text}")
    return "\n".join(lines) + "\n"


def make_zip(paths: list[Path], extra_files: dict[str, str] | None = None) -> bytes:
    """把切片与文案打成一个 zip。媒体已是压缩格式，用 STORED 更快"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        for p in paths:
            p = Path(p)
            if p.exists():
                zf.write(p, arcname=p.name)
        for name, content in (extra_files or {}).items():
            zf.writestr(name, content.encode("utf-8"))
    return buf.getvalue()
