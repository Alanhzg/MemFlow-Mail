"""FastAPI 请求结构。Request schemas for the FastAPI layer."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas import ApprovalDecision


class StartRunRequest(BaseModel):
    """启动一封模拟邮件的 Agent 流程。"""

    model_config = ConfigDict(extra="forbid")

    email_id: str = Field(min_length=1)
    thread_id: str | None = None


class ApprovalRequest(ApprovalDecision):
    """通过 HTTP 提交的审批结果。"""

