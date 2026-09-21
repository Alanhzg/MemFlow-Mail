"""FastAPI 请求结构。Request schemas for the FastAPI layer."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.schemas import ApprovalDecision


class StartRunRequest(BaseModel):
    """启动一封模拟邮件的 Agent 流程。"""

    model_config = ConfigDict(extra="forbid")

    email_id: str = Field(min_length=1)
    thread_id: str | None = None


class ApprovalRequest(ApprovalDecision):
    """通过 HTTP 提交的审批结果。"""


class QQAccountBindRequest(BaseModel):
    """绑定单个 QQ 邮箱时提交的邮箱地址和客户端授权码。"""

    model_config = ConfigDict(extra="forbid")

    email_address: str = Field(min_length=5, max_length=254)
    authorization_code: SecretStr = Field(min_length=6, max_length=128)

    @field_validator("email_address")
    @classmethod
    def require_qq_address(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not normalized.endswith(("@qq.com", "@foxmail.com")) or "@" not in normalized:
            raise ValueError("阶段2当前只支持 QQ 邮箱或 Foxmail 地址")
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
