"""确定性模型与人工审批的数据结构。Schemas for the model and HITL review."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Classification = Literal["IGNORE", "NOTIFY", "DRAFT", "ESCALATE"]
RiskLevel = Literal["low", "medium", "high"]


class TriageResult(BaseModel):
    """约束 MockModel 的分类输出，防止非法类别进入路由。"""

    model_config = ConfigDict(extra="forbid")

    classification: Classification
    risk_level: RiskLevel
    reason: str = Field(min_length=1)


class DraftResult(BaseModel):
    """确保生成的回复草稿不是空字符串。"""

    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1)
    provider: str = "mock"
    warning: str | None = None
    applied_memory_ids: list[str] = Field(default_factory=list)


class ApprovalDecision(BaseModel):
    """人在回路中恢复流程时提交的审批结果。"""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    edited_draft: str | None = None
    feedback: str | None = None

    @model_validator(mode="after")
    def edited_draft_only_when_approved(self) -> "ApprovalDecision":
        if self.decision == "reject" and self.edited_draft is not None:
            raise ValueError("edited_draft is only valid for an approved action")
        return self
