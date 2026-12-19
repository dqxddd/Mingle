import json
import os
from functools import lru_cache
from threading import Lock
from pathlib import Path
from faster_whisper import WhisperModel

try:  # 繁简转换不是硬依赖，缺了也能跑，只是文案里可能夹繁体
    import zhconv
except ImportError:
    zhconv = None

# 各语言的首句提示词，用于引导 Whisper 的标点与语种
LANG_PROMPTS = {
    "zh": "以下是普通话的句子。",
    "en": "The following is a spoken English sentence.",
}


def to_simplified(text: str, language: str = "zh") -> str:
    """Whisper 对中文经常输出繁体，统一转简体。

    实测 7 分钟中文科普视频，原样输出是「瑪雅人」「遺言」「國王」，
    直接拿去做文案没法用。纯英文内容原样返回，不受影响。
    """
    if not text or zhconv is None or language not in ("zh", "auto"):
        return text
    try:
        return zhconv.convert(text, "zh-cn")
    except Exception:  # 转换失败不能影响主流程
        return text


def transcript_cache_path(output_dir: Path, stem: str, language: str = "zh") -> Path:
    """转写缓存路径。中文沿用旧命名以复用已有缓存，其它语言单独区分。"""
    suffix = "" if language == "zh" else f".{language}"
    return output_dir / f"{stem}{suffix}.json"


_load_lock = Lock()


@lru_cache(maxsize=1)
def _load_model(model_size):
    from config import MODELS_DIR
    packaged = MODELS_DIR / model_size
    if (packaged / "model.bin").is_file():
        model_size = str(packaged)
    # A GPU can be detected even if the libraries needed at first inference
    # are missing. Use CPU unless the operator explicitly enables CUDA.
    if os.getenv("MINGLE_DEVICE", "cpu").lower() == "cuda":
        return WhisperModel(model_size, device="cuda", compute_type="float16")
    return WhisperModel(model_size, device="cpu", compute_type="int8")


def transcribe_audio(
    wav_path: Path,
    json_path: Path,
    model_size: str = "small",
    language: str = "zh",
    progress_cb=None,
):
    """执行转写并缓存为 JSON。

    默认使用 CPU，MINGLE_DEVICE=cuda 时启用显卡；
    progress_cb 接收 0~1 的实时进度，供前端渲染进度条。
    """
    if json_path.exists():
        with open(json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        # 词级时间戳是后加的 schema：旧缓存没有 words，视为过期重转一次
        if all("words" in item for item in data):
            # 旧缓存可能是繁体，读出来统一过一遍，避免老数据污染新结果
            for item in data:
                item["text"] = to_simplified(item["text"], language)
            if progress_cb:
                progress_cb(1.0)
            return data

    with _load_lock:
        model = _load_model(model_size)

    # language="auto" 时交给 Whisper 自动检测语种
    lang_code = None if language == "auto" else language
    prompt = LANG_PROMPTS.get(language) if lang_code else None

    segs, info = model.transcribe(
        str(wav_path),
        language=lang_code,
        beam_size=5,
        initial_prompt=prompt,
        vad_filter=True,
        word_timestamps=True,
    )

    total = float(getattr(info, "duration", 0.0) or 0.0)
    result = []
    for seg in segs:
        words = [{"start": round(w.start, 2), "end": round(w.end, 2), "word": w.word.strip()}
                 for w in (seg.words or []) if w.word.strip()]
        result.append({
            "start": round(seg.start, 2),
            "end": round(seg.end, 2),
            "text": to_simplified(seg.text.strip(), language),
            "words": words,
        })
        if progress_cb and total > 0:
            progress_cb(min(seg.end / total, 1.0))

    from tempfile import NamedTemporaryFile
    with NamedTemporaryFile(mode="w", dir=json_path.parent, delete=False, encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    Path(f.name).replace(json_path)
    return result
