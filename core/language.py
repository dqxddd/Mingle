"""语言相关的口径。

选段与排序都依赖「这句话是不是完整的一句」「这里是不是转折」「用户想要几段」
这类判断，而它们跟语言强相关：线索词、假设提示词、让步收尾词完全是两套，
序数词、列举单位、时长单位也各一套。

以前这些口径写死在中文上，英文素材在排序里等于没有线索分，
「九个办法」这类列举要求也只能按中文解析。
"""
from __future__ import annotations

import re

# 中英文通用的句末标点
SENTENCE_ENDINGS = "。？！.?!…"

CJK_PATTERN = re.compile(r"[\u3400-\u9fff]")


class LanguagePack:
    """一套语言相关的口径。"""

    def __init__(self, name, connectives, qualifiers, hedges, cues, purpose_cues,
                 ordinals, list_units, count_words, min_tail_chars,
                 count_units, duration_units, topic_pattern):
        self.name = name
        # 依赖句：以此开头说明上文缺失
        self.connectives = connectives
        # 假设性提示：片段不能从这里起
        self.qualifiers = qualifiers
        # 让步收尾：片段不能在这里止
        self.hedges = hedges
        # 用途线索词：正文里出现即加分
        self.cues = cues
        # 用户要求里的用途提示词：(提示词, 用途)
        self.purpose_cues = purpose_cues
        # 序数词，用于「九个办法」这类列举
        self.ordinals = ordinals
        # 列举单位
        self.list_units = list_units
        # 数词 -> 数值
        self.count_words = count_words
        # 片段尾部至少多少字才算有实质内容
        self.min_tail_chars = min_tail_chars
        # 「几段」的单位
        self.count_units = count_units
        # 「多少秒」的单位
        self.duration_units = duration_units
        # 从要求里提取主题的表达式
        self.topic_pattern = topic_pattern


ZH = LanguagePack(
    name="zh",
    connectives=("然后", "但是", "这个", "那么", "所以", "因此", "然而", "这就是"),
    qualifiers=("假设", "假如", "打个比方", "举个假想"),
    hedges=("但有例外", "但前提", "除非"),
    cues={
        "opening": ("为什么", "你知道", "有没有", "？", "?"),
        "evidence": ("因为", "例如", "举例", "数据", "研究"),
        "turning_point": ("但是", "后来", "意识到", "决定", "重新"),
        "closing": ("总之", "所以", "归根", "热爱", "最重要"),
    },
    purpose_cues=(("收尾", "closing"), ("结尾", "closing"),
                  ("转折", "turning_point"), ("开场", "opening")),
    ordinals=("一", "二", "三", "四", "五", "六", "七", "八", "九", "十"),
    list_units=("个", "种", "条", "项", "步"),
    count_words={},
    min_tail_chars=6,
    count_units=("段",),
    duration_units=("秒",),
    topic_pattern=r"关于(.+?)(?:的(?:原声|片段|部分)|[，。！]|$)",
)

EN = LanguagePack(
    name="en",
    connectives=("but ", "so ", "therefore", "that's why", "and then "),
    qualifiers=("suppose", "hypothetically", "let's say", "imagine"),
    hedges=("unless ", "except that", "with one exception", "but there is a catch"),
    cues={
        "opening": ("why", "you know", "have you ever", "what if", "?"),
        "evidence": ("because", "for example", "data", "research", "study", "survey"),
        "turning_point": ("but ", "realiz", "start over", "i decided"),
        "closing": ("in short", "all in all", "ultimately", "love", "kept me going"),
    },
    purpose_cues=(("ending", "closing"), ("conclusion", "closing"),
                  ("turning point", "turning_point"), ("turning", "turning_point"),
                  ("opening", "opening"), ("intro", "opening")),
    ordinals=("first", "second", "third", "fourth", "fifth",
              "sixth", "seventh", "eighth", "ninth", "tenth"),
    list_units=("ways", "steps", "points", "tips", "methods", "things", "ideas", "reasons"),
    count_words={
        "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
        "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    },
    min_tail_chars=14,
    count_units=("clips", "segments", "pieces", "snippets"),
    duration_units=("seconds", "secs", "s"),
    topic_pattern=r"about\s+(.+?)(?:\s+(?:clip|segment|part)\b|[.!?]|$)",
)

PACKS = {"zh": ZH, "en": EN}


def detect(text: str) -> LanguagePack:
    """按文本内容判断用哪套口径。

    中英混排时看比例：中文正文里夹一两个英文单词不算英文，
    英文正文里夹一两个中文词也不算中文。
    """
    sample = (text or "")[:4000]
    cjk = len(CJK_PATTERN.findall(sample))
    latin = sum(1 for ch in sample if ch.isascii() and ch.isalpha())
    return ZH if cjk and cjk * 4 >= latin else EN


def is_sentence_end(text: str) -> bool:
    """句子是否以句末标点收尾。"""
    t = (text or "").strip()
    return bool(t) and t[-1] in SENTENCE_ENDINGS


def ordinal_only(text: str, pack: LanguagePack) -> bool:
    """片段是不是只有一个序数词（模型只选了「第九」这类）。"""
    stripped = (text or "").strip()
    if pack.name == "zh":
        return bool(re.fullmatch(r"(?:那么?|然后|接着)?第[一二三四五六七八九十\d]+(?:个|条|种)?(?:就是)?",
                                 stripped))
    return bool(re.fullmatch(r"(?:and\s+|so\s+|then\s+|now\s+)?the\s+(?:"
                             + "|".join(pack.ordinals) + r")\b", stripped, re.IGNORECASE))
