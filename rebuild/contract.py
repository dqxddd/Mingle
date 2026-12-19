"""产品契约的可执行数据模型。

这里保持领域字段稳定。媒体处理、模型推理和网页接口都围绕这些结构协作。

评分有两种口径，但总分统一到 0~1：
- 本地排序看主题相关度、任务契合度、语义完整度、故事性；
- 模型精排看开场抓力、逻辑完整、共鸣金句、话题贴合。
维度不一样是事实，所以用可辨识联合把两套分开表达，而不是硬塞进一个模型。
"""
from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field

Purpose = Literal["opening", "evidence", "turning_point", "closing"]


class TaskRequest(BaseModel):
    """一次片段提取任务的用户意图。"""

    source: str = Field(min_length=1)
    topic: str = Field(min_length=2, max_length=300)
    purpose: Purpose = "evidence"
    context: str = Field(default="", max_length=2000)
    clip_target: int = Field(default=60, ge=30, le=120)
    top_k: int = Field(default=3, ge=1, le=8)


class LocalScores(BaseModel):
    """本地排序的可解释评分，范围 0 到 1。"""

    kind: Literal["local"] = "local"
    total: float = Field(ge=0, le=1)
    topic_relevance: float = Field(ge=0, le=1)
    task_fit: float = Field(ge=0, le=1)
    completeness: float = Field(ge=0, le=1)
    story: float = Field(ge=0, le=1)


class SemanticScores(BaseModel):
    """模型精排的可解释评分。四维是 0~100 的原始分，total 归一到 0 到 1。"""

    kind: Literal["semantic"] = "semantic"
    total: float = Field(ge=0, le=1)
    hook: float = Field(ge=0, le=100)
    flow: float = Field(ge=0, le=100)
    value: float = Field(ge=0, le=100)
    trend: float = Field(ge=0, le=100)


ClipScores = Annotated[Union[LocalScores, SemanticScores], Field(discriminator="kind")]


class ClipCandidate(BaseModel):
    """最终展示和导出共用的片段结构。"""

    id: int
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    # 片段覆盖的转写句子范围，first/last 都是句号
    first: int = Field(ge=0)
    last: int = Field(ge=0)
    text: str
    title: str = "高光片段"
    quote: str = ""
    reason: str = ""
    scores: ClipScores
    evidence_sentence_ids: list[int] = Field(default_factory=list)
    required_context_sentence_ids: list[int] = Field(default_factory=list)
    clip_url: str | None = None

    @property
    def duration(self) -> float:
        return round(max(0.0, self.end - self.start), 2)
