"""FastAPI 请求结构。Request schemas for the FastAPI layer."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from app.chinese_datetime import DEFAULT_TIMEZONE
from app.schemas import ApprovalDecision


class StartRunRequest(BaseModel):
    """启动一封模拟邮件的 Agent 流程。"""

    model_config = ConfigDict(extra="forbid")

    email_id: str = Field(min_length=1)
    thread_id: str | None = None
    reprocess: bool = False


class ApprovalRequest(ApprovalDecision):
    """通过 HTTP 提交的审批结果。"""


class MailAccountActivateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: str = Field(min_length=1, max_length=128)


class MailAccountBindRequest(BaseModel):
    """IMAP/SMTP 帐户绑定参数。"""

    model_config = ConfigDict(extra="forbid")

    provider: Literal["qq", "163", "126", "yeah"] = "qq"
    email_address: str = Field(min_length=5, max_length=254)
    authorization_code: SecretStr = Field(min_length=6, max_length=128)

    @field_validator("email_address")
    @classmethod
    def require_provider_domain(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized or "." not in normalized.rsplit("@", 1)[-1]:
            raise ValueError("请输入有效邮箱地址")
        return normalized


class MemoryCreateRequest(BaseModel):
    """用户明确创建的长期偏好或规则。"""

    model_config = ConfigDict(extra="forbid")

    memory_type: Literal["semantic", "procedural"]
    content: str = Field(min_length=1, max_length=2000)
    scope: Literal["global", "account"] = "account"


class MemoryUpdateRequest(BaseModel):
    """编辑、启用或停用一条已有记忆。"""

    model_config = ConfigDict(extra="forbid")

    content: str | None = Field(default=None, min_length=1, max_length=2000)
    status: Literal["active", "candidate", "inactive", "archived"] | None = None
    importance: float | None = Field(default=None, ge=0, le=1)


class CalendarEventInput(BaseModel):
    """创建或修改日程时使用的结构化事件。"""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=200)
    start_at: datetime
    end_at: datetime
    timezone: str = DEFAULT_TIMEZONE
    attendees: list[str] = Field(default_factory=list, max_length=50)
    description: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def end_must_follow_start(self) -> "CalendarEventInput":
        if self.end_at <= self.start_at:
            raise ValueError("日程结束时间必须晚于开始时间")
        return self


class CalendarProposalRequest(BaseModel):
    """把日历创建、修改或删除操作提交到 HITL。"""

    model_config = ConfigDict(extra="forbid")

    action: Literal["create", "update", "delete"]
    event_id: str | None = None
    event: CalendarEventInput | None = None

    @model_validator(mode="after")
    def require_fields_for_action(self) -> "CalendarProposalRequest":
        if self.action in {"update", "delete"} and not self.event_id:
            raise ValueError("修改或删除日程时必须提供 event_id")
        if self.action in {"create", "update"} and self.event is None:
            raise ValueError("创建或修改日程时必须提供 event")
        return self


class CalendarDecisionRequest(BaseModel):
    """批准日程操作时允许用户最后修改事件内容。"""

    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    event: CalendarEventInput | None = None
    feedback: str | None = Field(default=None, max_length=1000)
