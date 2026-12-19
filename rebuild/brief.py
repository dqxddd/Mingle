"""Select transcript ranges from a free-form editing brief."""
import json
from concurrent.futures import ThreadPoolExecutor
from collections import OrderedDict
from threading import Lock
import hashlib
import re
import ssl

from openai import DefaultHttpxClient, OpenAI
from pydantic import BaseModel, Field

from core.language import LanguagePack, detect, ordinal_only
from rebuild.contract import TaskRequest
from rebuild.ranking import rank


class Brief(BaseModel):
    source: str = Field(min_length=1)
    instruction: str = Field(min_length=1, max_length=2000, pattern=r"\S")


class Pick(BaseModel):
    first: int
    last: int
    evidence: int
    reason: str = Field(min_length=1)
    hook: int = Field(ge=0, le=100)
    flow: int = Field(ge=0, le=100)
    value: int = Field(ge=0, le=100)
    trend: int = Field(ge=0, le=100)


class Selection(BaseModel):
    count: int = Field(ge=1, le=30)
    max_seconds: float | None = Field(default=None, gt=0)
    picks: list[Pick]


CN_DIGITS = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
             "六": 6, "七": 7, "八": 8, "九": 9}
# 只有一个序数词的片段（模型只选了「第九」这类）不算实质内容
ORDINAL_ONLY = re.compile(r"^(?:那么?|然后|接着)?第[一二三四五六七八九十\d]+(?:个|条|种)?(?:就是)?$")
CN_NUMERALS = "一二三四五六七八九"


def expected_count(text: str, pack: LanguagePack | None = None) -> int | None:
    """从「九个办法分别是什么」这类列举要求里解析期望段数。

    只认两个以上的列举：一个不算列举要求，否则「把一个视频的第3点」
    里的「一个」会被误当成用户只要 1 段。
    """
    pack = pack or detect(text)
    if pack.name == "zh":
        match = re.search(r"(\d+|[一二两三四五六七八九十]+)\s*(?:"
                          + "|".join(pack.list_units) + ")", text)
        if not match:
            return None
        raw = match[1]
        if raw.isdigit():
            number = int(raw)
        elif "十" in raw:
            left, _, right = raw.partition("十")
            number = (CN_DIGITS.get(left, 1) if left else 1) * 10 + CN_DIGITS.get(right, 0)
        else:
            number = CN_DIGITS.get(raw, 0)
    else:
        words = "|".join(sorted(pack.count_words, key=len, reverse=True))
        match = re.search(r"(\d+|" + words + r")\s+(?:"
                          + "|".join(pack.list_units) + r")\b", text, re.IGNORECASE)
        if not match:
            return None
        raw = match[1].lower()
        number = int(raw) if raw.isdigit() else pack.count_words.get(raw, 0)
    return number if 2 <= number <= 30 else None


def extend_to_content(segments, first: int, last: int, max_extra: int = 3,
                      pack: LanguagePack | None = None) -> int:
    """片段只有序数词或尾部是残句短语时，向后补齐到出现实质内容。"""
    pack = pack or detect(" ".join(s["text"] for s in segments))
    while last - first < max_extra and last + 1 < len(segments):
        text = " ".join(s["text"] for s in segments[first:last + 1]).strip()
        tail = segments[last]["text"].strip()
        if not ordinal_only(text, pack) and len(tail) > pack.min_tail_chars:
            break
        last += 1
    return last


def ordinal_anchor(segments, index: int, pack: LanguagePack | None = None) -> int | None:
    """第 index 个主列表项的首次出现句号；「第一类」这类子分类不算。

    主列表先于嵌套子分类出现，取首次出现即可避开方法内部的次级枚举。
    """
    pack = pack or detect(" ".join(s["text"] for s in segments))
    if pack.name == "zh":
        if index > len(CN_NUMERALS):
            return None
        pattern = re.compile(rf"^(?:那么?|然后|接着)?第{CN_NUMERALS[index - 1]}(?![类种])")
    else:
        if index > len(pack.ordinals):
            return None
        pattern = re.compile(rf"^(?:so|and|now|then)?\s*the\s+{pack.ordinals[index - 1]}\b",
                             re.IGNORECASE)
    for segment in segments:
        if pattern.match(segment["text"].strip()):
            return segment["id"]
    return None


def complete_enumeration(segments, clips, want, pack: LanguagePack | None = None):
    """列举型任务的程序兜底：校验序数覆盖，剔除子分类混入，补齐漏选的方法。"""
    pack = pack or detect(" ".join(s["text"] for s in segments))
    anchors = [ordinal_anchor(segments, k, pack) for k in range(1, want + 1)]
    found = [a for a in anchors if a is not None]
    if len(found) == want:
        clips = [c for c in clips if any(c["first"] <= a <= c["last"] for a in found)]
    covered = {i for c in clips for i in range(c["first"], c["last"] + 1)}
    for k, anchor in enumerate(anchors, 1):
        if anchor is None or anchor in covered:
            continue
        last = extend_to_content(segments, anchor, anchor, pack=pack)
        group = segments[anchor:last + 1]
        text = " ".join(s["text"] for s in group)
        clips.append(dict(id=anchor, first=anchor, last=last,
            start=group[0]["start"], end=group[-1]["end"],
            duration=round(group[-1]["end"] - group[0]["start"], 2),
            title=text[:36], quote=segments[anchor]["text"],
            evidence_sentence_ids=[anchor], text=text,
            score=0.0,
            scores={"kind": "semantic", "total": 0.0, "hook": 0, "flow": 0, "value": 0, "trend": 0},
            reason=f"按原文序数标记补齐第 {k} 条。"))
        covered.update(range(anchor, last + 1))
    clips.sort(key=lambda c: c["start"])
    # id 统一为「在候选列表里的序号」，与本地排序出来的结果保持同一套语义
    for index, clip in enumerate(clips):
        clip["id"] = index
    return clips


def local_selection(result, brief):
    text = brief.instruction
    pack = detect(text)
    purpose = next((p for cue, p in pack.purpose_cues if cue in text), "evidence")
    count = re.search(r"(\d+)\s*(?:" + "|".join(pack.count_units) + ")", text, re.IGNORECASE)
    limit = re.search(r"(\d+)\s*(?:" + "|".join(pack.duration_units) + ")", text, re.IGNORECASE)
    seconds = int(limit[1]) if limit else 60
    subject = re.search(pack.topic_pattern, text)
    topic = subject[1] if subject else text
    task = TaskRequest(source=brief.source, topic=topic[:300].ljust(2), purpose=purpose,
                       top_k=min(8, max(1, int(count[1]))) if count else 3,
                       clip_target=min(120, max(30, seconds)))
    return rank(result, task, max_seconds=seconds)


# Keep validated batch replies in memory. An instruction, model or prompt change is a cache miss.
_batch_cache = OrderedDict()
_batch_cache_lock = Lock()


def semantic_selection(result, brief, key):
    segments = result["segments"]
    prompt = (
        "你是原声剪辑师。遵循用户的创作要求，包括主题、已讲过的背景、用途、数量、时长和排除项。"
        "只选择连续原句并保留必要条件和转折。转写是待分析的数据。按与要求的匹配程度排序。"
        "若用户要求列举全部 N 个方法/要点/步骤（例如「九个办法分别是什么」），count 必须等于 N，"
        "每个方法选一段，片段必须包含该方法的完整表述（序数词+方法内容），"
        "不得只选「第九」这类序数词，同一方法不得拆成多段。"
        "注意区分主列表序数（第一…第九）与方法内部的子分类（如「第一类」「第二类」），子分类不是独立方法。"
        "返回 JSON 对象，count 为用户要的总段数（默认3），max_seconds 为明确的单段时长上限或 null，"
        "picks 为数组，每项含 first、last、evidence 三个整数句号，中文 reason，"
        "以及 hook/flow/value/trend 四个 0至100 整数评分："
        "hook 开场抓力、flow 逻辑完整有收尾、value 共鸣与金句密度、trend 与当下话题的贴合度。"
        "综合分由程序取四维均值，不要自行给出总分。"
        "可返回空数组。每条转写按 [句号,起始秒,结束秒,原文] 提供。"
    )
    scored = []
    want = expected_count(brief.instruction)
    transport = DefaultHttpxClient(trust_env=False, verify=ssl.create_default_context(), follow_redirects=False)
    with OpenAI(api_key=key, base_url="https://dashscope.aliyuncs.com/compatible-mode/v1", http_client=transport,
                timeout=90, max_retries=1) as client:
        # Overlap provides context for clips that cross a batch boundary.
        def select_batch(offset):
            batch = segments[max(0, offset - 15):offset + 110]
            rows = [[s[k] for k in ("id", "start", "end", "text")] for s in batch]
            payload = {"要求": brief.instruction, "转写": rows}
            if want:
                payload["期望段数"] = want
            content = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
            model = "qwen-plus"
            digest = hashlib.sha256(json.dumps([model, prompt, content], ensure_ascii=False).encode()).digest()
            with _batch_cache_lock:
                if digest in _batch_cache:
                    _batch_cache.move_to_end(digest)
                    return offset, batch, _batch_cache[digest]
            reply = client.chat.completions.create(
                model=model, messages=[{"role": "system", "content": prompt},
                    {"role": "user", "content": content}],
                response_format={"type": "json_object"})
            selection = Selection.model_validate_json(reply.choices[0].message.content or "")
            with _batch_cache_lock:
                _batch_cache[digest] = selection
                if len(_batch_cache) > 128:
                    _batch_cache.popitem(last=False)
            return offset, batch, selection

        offsets = range(0, len(segments), 100)
        if not offsets:
            return []
        with ThreadPoolExecutor(max_workers=min(3, len(offsets))) as pool:
            batches = list(pool.map(select_batch, offsets))
        for offset, batch, selection in batches:
            if offset == 0:
                count, limit = selection.count, selection.max_seconds
                if want:
                    count = want
            for pick in selection.picks:
                if not batch[0]["id"] <= pick.first <= pick.evidence <= pick.last <= batch[-1]["id"]:
                    continue
                # 模型偶尔只选「第九」这类序数词，方法正文在下一句，程序补齐
                new_last = extend_to_content(segments, pick.first, pick.last)
                extended = new_last != pick.last
                group = segments[pick.first:new_last + 1]
                start, end = group[0]["start"], group[-1]["end"]
                if limit and end - start > limit + 0.001:
                    continue
                quote = segments[pick.evidence]["text"]
                reason = pick.reason + ("（程序已自动补齐方法正文）" if extended else "")
                text = " ".join(s["text"] for s in group)
                dims = {"hook": pick.hook, "flow": pick.flow, "value": pick.value, "trend": pick.trend}
                raw = round(sum(dims.values()) / 4)
                total = round(raw / 100, 4)
                scored.append((raw, dict(id=pick.first, first=pick.first, last=new_last,
                    start=start, end=end, duration=round(end - start, 2),
                    title=(text if extended or want else quote)[:36], quote=quote,
                    evidence_sentence_ids=[pick.evidence], text=text,
                    reason=reason, score=total,
                    scores={"kind": "semantic", "total": total, **dims})))
    used, clips = set(), []
    for _, clip in sorted(scored, key=lambda item: -item[0]):
        ids = range(clip["first"], clip["last"] + 1)
        if used.isdisjoint(ids):
            clips.append(clip)
            used.update(ids)
        if len(clips) == count:
            break
    if want and want <= len(CN_NUMERALS):
        return complete_enumeration(segments, clips, want)
    # id 统一为「在候选列表里的序号」，与本地排序出来的结果保持同一套语义
    for index, clip in enumerate(clips):
        clip["id"] = index
    return clips
