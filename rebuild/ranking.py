"""Local, explainable retrieval over timestamped transcript sentences."""
import re

from core.language import detect, is_sentence_end
from rebuild.contract import TaskRequest

LABELS = {"opening": "开场", "evidence": "论据", "turning_point": "转折", "closing": "收尾"}


def tokens(text):
    terms = set()
    for word in re.findall(r"[a-z0-9]+|[\u3400-\u9fff]+", text.lower()):
        if not word.isascii() and len(word) > 1:
            terms.update(word[i:i + 2] for i in range(len(word) - 1))
        else:
            terms.add(word)
    return terms


def rank(result, task: TaskRequest, *, max_seconds=None):
    segments = result["segments"]
    topic = tokens(task.topic)
    context = tokens(task.context)
    # 线索词、假设提示词、让步收尾词跟语言强相关，按转写文本选一套口径
    pack = detect(" ".join(s["text"] for s in segments[:60]))
    windows = {(c["evidence_sentence_ids"][0], c["evidence_sentence_ids"][-1])
               for c in result["candidates"]}
    # Short quotes and turns spanning an R1 boundary both need a chance to compete.
    for first in range(len(segments)):
        for last in range(first, min(first + 5, len(segments))):
            if segments[last]["end"] - segments[first]["start"] > task.clip_target:
                break
            windows.add((first, last))

    ranked = []
    for first, last in sorted(windows):
        group = segments[first:last + 1]
        if max_seconds is not None and group[-1]["end"] - group[0]["start"] > max_seconds:
            continue
        text = " ".join(s["text"] for s in group)
        prior = segments[first - 1]["text"].strip().lower() if first else ""
        # Avoid starting inside a hypothetical example or ending before its caveat.
        if any(marker in prior for marker in pack.qualifiers):
            continue
        following = segments[last + 1]["text"].strip().lower() if last + 1 < len(segments) else ""
        if following.startswith(pack.hedges):
            continue
        words = tokens(text)
        hits = topic & words
        if not hits:
            continue
        relevance = len(hits) / max(1, len(topic))
        overlap = len(context & words) / max(1, len(words))
        cues = [cue for cue in pack.cues[task.purpose] if cue in text.lower()]
        count = len(group)
        compact = 1 / count
        shape = compact if task.purpose in ("closing", "opening") else min(count / 3, 1)
        fit = (0.55 * shape + 0.45 * min(1, len(cues) / 2)) * (1 - overlap)
        evidence = max(group, key=lambda s: len(tokens(s["text"]) & topic))
        complete = (int(not text.strip().lower().startswith(pack.connectives)) +
                    int(is_sentence_end(text))) / 2
        story = min(1, sum(cue in text.lower() for cue in pack.cues["turning_point"]) / 2)
        score = 0.50 * relevance + 0.38 * fit + 0.08 * complete + 0.04 * story
        reason = f"原文对应主题词「{'、'.join(sorted(hits)[:4])}」。作为{LABELS[task.purpose]}候选，共 {count} 条转写"
        if cues:
            reason += f"，含表达「{cues[0].strip()}」"
        if context:
            reason += f"，与已有文案的词项重合占本段 {overlap:.0%}"
        ranked.append((score, words, {
            "id": len(ranked), "start": group[0]["start"], "end": group[-1]["end"],
            "duration": round(group[-1]["end"] - group[0]["start"], 2),
            "text": text, "title": evidence["text"][:36], "quote": evidence["text"],
            "reason": reason + "。", "evidence_sentence_ids": [evidence["id"]],
            "first": first, "last": last,
            "score": round(score, 4),
            "scores": {
                "kind": "local", "total": round(score, 4),
                "topic_relevance": round(relevance, 4),
                "task_fit": round(fit, 4),
                "completeness": round(complete, 4),
                "story": round(story, 4),
            },
            "boundary_check": "建议回听前后文" if complete < 1 else "句界完整，请核对原意",
        }))
    selected = []
    used = set()
    previous_words = []
    for _, words, clip in sorted(ranked, key=lambda item: -item[0]):
        ids = range(clip["first"], clip["last"] + 1)
        if used.intersection(ids) or any(len(words & old) / len(words | old) > .8 for old in previous_words):
            continue
        selected.append(clip)
        used.update(ids)
        previous_words.append(words)
        if len(selected) == task.top_k:
            break
    # id 统一为「在候选列表里的序号」，与模型选段出来的结果保持同一套语义
    for index, clip in enumerate(selected):
        clip["id"] = index
    return selected
