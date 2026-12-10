"""HTTP 响应模型。Response models that define the public API contract.

这些模型是前端 `types.ts` 的生成来源，也是 `response_model` 的校验依据。
设计原则：

- 前端直接使用的扁平结构使用严格字段声明，多余或缺失都会在契约测试里暴露。
- 审计用途的深层结构（图状态、轨迹事件、结构化记忆值）使用
  ``extra="allow"``，允许后续在节点内追加调试字段而不影响接口契约。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# 响应模型统一允许扩展：后端多返回字段时不会 500，也不会被静默丢弃，
# 而是由 tests/test_api_contract.py 的契约快照比对发现变化。
_OPEN = ConfigDict(extra="allow")


class SummaryResponse(BaseModel):
    """侧边栏徽标使用的待办计数。"""

    model_config = _OPEN

    pending_approvals: int
    pending_calendar: int


class HealthResponse(BaseModel):
    model_config = _OPEN

    status: str
    stage: str
    provider: str
    model: str
    timezone: str


class SavedMailAccountResponse(BaseModel):
    model_config = _OPEN

    account_id: str
    provider: str
    email_address: str
    status: str
    last_error: str | None = None
    is_active: bool


class MailSyncStateResponse(BaseModel):
    model_config = _OPEN

    cursor: str | None = None
    status: str
    last_error: str | None = None
    last_synced_at: str | None = None


class MailAccountStatusResponse(BaseModel):
    """未绑定邮箱时只有 connected/provider/model/saved_accounts 四个字段。"""

    model_config = _OPEN

    connected: bool
    provider: str
    model: str
    account_id: str | None = None
    email_address: str | None = None
    status: str | None = None
    last_error: str | None = None
    sync: MailSyncStateResponse | None = None
    saved_accounts: list[SavedMailAccountResponse] = Field(default_factory=list)


class MailConnectionTestResponse(BaseModel):
    model_config = _OPEN

    ok: bool
    provider: str
    imap: bool
    smtp: bool


class MailSyncResultResponse(BaseModel):
    model_config = _OPEN

    ok: bool
    fetched: int
    inserted: int
    cursor: str | None = None


class MailMessageResponse(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    message_id: str
    from_: str = Field(alias="from")
    from_name: str | None = None
    to: list[str] = Field(default_factory=list)
    subject: str
    body: str
    account_id: str


class MessagePageResponse(BaseModel):
    model_config = _OPEN

    items: list[MailMessageResponse]
    total: int
    offset: int
    limit: int
    has_more: bool


class DetectedTaskResponse(BaseModel):
    model_config = _OPEN

    task_id: str
    title: str
    due_text: str | None = None
    due_at: str | None = None
    source: str
    status: str


class PriorityReasonResponse(BaseModel):
    model_config = _OPEN

    code: str
    label: str


class PlanStepResponse(BaseModel):
    model_config = _OPEN

    order: int
    tool: str
    tool_label: str
    action: str
    effect: str
    reason: str
    requires_approval: bool
    status: str


class ActionPlanResponse(BaseModel):
    model_config = _OPEN

    classification: str
    goal: str
    task_count: int
    steps: list[PlanStepResponse] = Field(default_factory=list)


class MemoryRecordResponse(BaseModel):
    """长期记忆；`structured_value` 允许各来源写入不同键。"""

    model_config = _OPEN

    memory_id: str
    user_id: str
    account_id: str | None = None
    memory_type: str
    content: str
    source_type: str
    source_id: str
    confidence: float
    importance: float
    status: str
    fingerprint: str | None = None
    evidence_count: int
    version: int
    valid_from: str | None = None
    valid_to: str | None = None
    created_at: str
    updated_at: str
    structured_value: dict[str, Any] = Field(default_factory=dict)


class RetrievedMemoryResponse(BaseModel):
    """运行状态里保存的记忆检索快照。

    这是历史快照而不是当前记忆记录：旧版本运行留下的 ``state_json``
    可能缺少后来新增的列（例如 ``importance``、``evidence_count``），
    所以所有字段都必须可选，否则读取旧数据会直接 500。
    """

    model_config = _OPEN

    memory_id: str
    user_id: str | None = None
    account_id: str | None = None
    memory_type: str | None = None
    content: str = ""
    source_type: str | None = None
    source_id: str | None = None
    confidence: float | None = None
    importance: float | None = None
    status: str | None = None
    fingerprint: str | None = None
    evidence_count: int | None = None
    version: int | None = None
    valid_from: str | None = None
    valid_to: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    structured_value: dict[str, Any] = Field(default_factory=dict)
    score: float | None = None
    topic_match: bool | None = None
    contact_match: bool | None = None
    match_reason: str | None = None
    evidence_group: str | None = None


class TraceEventResponse(BaseModel):
    """执行轨迹事件；不同节点携带不同字段，因此允许扩展。"""

    model_config = _OPEN

    node: str


class TokenUsageResponse(BaseModel):
    """单次模型调用的 Token 消耗；字段为 null 表示无法获知。"""

    model_config = _OPEN

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    cached_tokens: int | None = None


class CitationResponse(BaseModel):
    """草稿的一条依据。

    ``used=False`` 有两种含义，由 ``reason`` 区分：
    模型声明用了但检索结果里没有（引用失效），或文档已提供但正文未体现。
    """

    model_config = _OPEN

    kind: Literal["memory", "document"]
    id: str
    title: str | None = None
    snippet: str | None = None
    used: bool = True
    reason: str | None = None


class DraftMetadataResponse(BaseModel):
    """草稿来源信息；usage 为 null 表示未调用模型（本地模板回退）。"""

    model_config = _OPEN

    provider: str | None = None
    warning: str | None = None
    applied_memory_ids: list[str] = Field(default_factory=list)
    usage: TokenUsageResponse | None = None
    citations: list[CitationResponse] = Field(default_factory=list)


class MailAgentStateResponse(BaseModel):
    """LangGraph 的完整状态快照，供执行轨迹与调试使用。

    不同分类路径会产生不同字段，所以除关键字段外一律可选并允许扩展。
    """

    model_config = _OPEN

    thread_id: str | None = None
    user_id: str | None = None
    account_id: str | None = None
    email: dict[str, Any] = Field(default_factory=dict)
    classification: str | None = None
    risk_level: str | None = None
    priority: str | None = None
    priority_reasons: list[PriorityReasonResponse] = Field(default_factory=list)
    detected_tasks: list[DetectedTaskResponse] = Field(default_factory=list)
    plan: ActionPlanResponse | None = None
    retrieved_memories: list[RetrievedMemoryResponse] = Field(default_factory=list)
    applied_rules: list[dict[str, Any]] = Field(default_factory=list)
    draft: str | None = None
    draft_metadata: DraftMetadataResponse | None = None
    calendar_suggestion: dict[str, Any] | None = None
    approval: dict[str, Any] | None = None
    execution_result: dict[str, Any] | None = None
    trace_events: list[TraceEventResponse] = Field(default_factory=list)


class AgentRunResponse(BaseModel):
    model_config = _OPEN

    thread_id: str
    email_id: str
    status: str
    classification: str | None = None
    risk_level: str | None = None
    draft: str | None = None
    state: MailAgentStateResponse
    created_at: str
    updated_at: str


class StartRunResponse(AgentRunResponse):
    """启动运行额外返回是否复用了已有结果。"""

    reused: bool = False


class ApprovalEvidenceResponse(BaseModel):
    model_config = _OPEN

    memory_id: str
    memory_type: str
    content: str
    score: float | None = None
    source_type: str | None = None
    source_id: str | None = None
    status: str | None = None
    evidence_group: str | None = None
    match_reason: str | None = None
    contact_match: bool | None = None


class ApprovalRequestResponse(BaseModel):
    """审批请求体；拒绝分支与高风险分支的字段不完全一致。"""

    model_config = _OPEN

    action: str
    risk_level: str
    reason_codes: list[str] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)
    original_email: dict[str, Any] = Field(default_factory=dict)
    used_memories: list[str] = Field(default_factory=list)
    memory_evidence: list[ApprovalEvidenceResponse] = Field(default_factory=list)
    detected_tasks: list[DetectedTaskResponse] = Field(default_factory=list)
    priority: str | None = None
    priority_reasons: list[PriorityReasonResponse] = Field(default_factory=list)
    plan: ActionPlanResponse | None = None
    draft_warning: str | None = None
    draft_citations: list[CitationResponse] = Field(default_factory=list)


class ApprovalTaskResponse(BaseModel):
    model_config = _OPEN

    task_id: str
    thread_id: str
    status: str
    request: ApprovalRequestResponse
    decision: dict[str, Any] | None = None
    created_at: str
    updated_at: str


class CalendarEventResponse(BaseModel):
    model_config = _OPEN

    event_id: str
    title: str
    start_at: str
    end_at: str
    timezone: str
    attendees: list[str] = Field(default_factory=list)
    description: str = ""
    provider: str | None = None


class CalendarFreeSlotResponse(BaseModel):
    model_config = _OPEN

    start_at: str
    end_at: str


class CalendarApprovalResponse(BaseModel):
    model_config = _OPEN

    task_id: str
    action: str
    status: str
    event: dict[str, Any] = Field(default_factory=dict)
    event_id: str | None = None
    source_id: str
    source_thread_id: str | None = None
    decision: dict[str, Any] | None = None
    created_at: str
    updated_at: str


class CalendarDecisionResultResponse(BaseModel):
    model_config = _OPEN

    executed: bool
    status: str
    action: str | None = None
    event: dict[str, Any] | None = None


class AgentRunSummaryResponse(BaseModel):
    """运行记录摘要，不含完整状态快照。

    列表页只需要这些字段；完整状态用 `GET /api/runs/{thread_id}` 单条获取，
    避免把检索记忆和邮件正文在列表里重复传输。
    """

    model_config = _OPEN

    thread_id: str
    email_id: str
    status: str
    classification: str | None = None
    risk_level: str | None = None
    draft: str | None = None
    email_subject: str | None = None
    email_from: str | None = None
    detected_task_count: int = 0
    due_task_count: int = 0
    created_at: str
    updated_at: str


class AgentRunPageResponse(BaseModel):
    """运行记录分页结果。"""

    model_config = _OPEN

    items: list[AgentRunSummaryResponse]
    total: int
    offset: int
    limit: int
    has_more: bool


class MemoryPageResponse(BaseModel):
    """长期记忆分页结果。"""

    model_config = _OPEN

    items: list[MemoryRecordResponse]
    total: int
    offset: int
    limit: int
    has_more: bool
