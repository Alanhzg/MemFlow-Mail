export type Page = "account" | "inbox" | "detail" | "approvals" | "calendar" | "memories" | "trace";

/** 侧边栏徽标使用的待办计数。 */
export interface ApiSummary {
  pending_approvals: number;
  pending_calendar: number;
}

export interface SavedMailAccount {
  account_id: string;
  provider: string;
  email_address: string;
  status: string;
  last_error?: string | null;
  is_active: boolean;
}

export interface MailAccountStatus {
  connected: boolean;
  provider: string;
  model?: string;
  account_id?: string;
  email_address?: string;
  status?: string;
  last_error?: string | null;
  sync?: {
    cursor?: string | null;
    status: string;
    last_error?: string | null;
    last_synced_at?: string | null;
  } | null;
  saved_accounts?: SavedMailAccount[];
}

export interface SyncResult {
  ok: boolean;
  fetched: number;
  inserted: number;
  cursor?: string | null;
}

export interface MailMessage {
  message_id: string;
  from: string;
  from_name?: string;
  to?: string[];
  subject: string;
  body: string;
  account_id?: string;
  received_at?: string | null;
  attachments?: Array<{ filename: string; content_type: string; size: number }>;
}
/** 分页响应的统一形状，与后端 `{items,total,offset,limit,has_more}` 一致。 */
export interface PagedResult<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
  has_more: boolean;
}

export type MessagePage = PagedResult<MailMessage>;
/** 运行记录摘要，不含完整状态快照；详情用 `api.run(threadId)` 获取。 */
export interface AgentRunSummary {
  thread_id: string;
  email_id: string;
  status: string;
  classification?: string | null;
  risk_level?: string | null;
  draft?: string | null;
  email_subject?: string | null;
  email_from?: string | null;
  detected_task_count?: number;
  due_task_count?: number;
  created_at: string;
  updated_at: string;
}

export type AgentRunPage = PagedResult<AgentRunSummary>;
export type MemoryPage = PagedResult<MemoryRecord>;

/** SSE 流式事件，与后端 `start_stream` 产出的结构一一对应。 */
export type StreamEvent =
  | { type: "started"; thread_id: string }
  | { type: "node"; node: string }
  | { type: "draft_delta"; kind?: string; value: string }
  | { type: "draft_done"; value: string }
  | { type: "draft_reset" }
  | { type: "interrupt"; thread_id: string }
  | { type: "done"; reused: boolean; thread_id: string; status?: string; classification?: string }
  | { type: "error"; status: number; detail: string };

export interface TraceEvent {
  node: string;
  status: string;
  /** 该节点执行耗时（毫秒）；被 interrupt 中断的节点不会有值。 */
  elapsed_ms?: number;
  [key: string]: unknown;
}

export interface DetectedTask {
  task_id: string;
  title: string;
  due_text?: string | null;
  due_at?: string | null;
  source: "email_explicit_request";
  status: "open";
}

export interface PlanStep {
  order: number;
  tool: string;
  tool_label: string;
  action: string;
  reason: string;
  effect: "read" | "compute" | "human_gate" | "external_write" | "local_write";
  requires_approval: boolean;
  status: "planned";
}

export interface ActionPlan {
  goal: string;
  classification: string;
  task_count: number;
  steps: PlanStep[];
}

/** 单次模型调用的 Token 消耗；null 表示未调用模型（本地模板回退）。 */
export interface TokenUsage {
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  total_tokens?: number | null;
  cached_tokens?: number | null;
}

/** 草稿的一条依据；used=false 表示模型声明用了但找不到，或文档未体现在正文。 */
export interface DraftCitation {
  kind: "memory" | "document";
  id: string;
  title?: string | null;
  snippet?: string | null;
  used: boolean;
  reason?: string | null;
}

export interface AgentState {
  thread_id: string;
  classification?: "IGNORE" | "NOTIFY" | "DRAFT" | "ESCALATE";
  risk_level?: "low" | "medium" | "high";
  priority?: "low" | "normal" | "high" | "urgent";
  priority_reasons?: Array<{ code: string; label: string; source_memory_id?: string | null }>;
  draft?: string;
  draft_metadata?: {
    provider?: string;
    warning?: string | null;
    applied_memory_ids?: string[];
    usage?: TokenUsage | null;
    citations?: DraftCitation[];
  } | null;
  execution_result?: {
    executed: boolean;
    status: string;
    message_id?: string | null;
  };
  trace_events?: TraceEvent[];
  detected_tasks?: DetectedTask[];
  plan?: ActionPlan;
  [key: string]: unknown;
}

export interface AgentRun {
  reused?: boolean;
  thread_id: string;
  email_id: string;
  status: string;
  classification?: string;
  risk_level?: string;
  draft?: string;
  state: AgentState;
  created_at: string;
  updated_at: string;
}

export interface ApprovalTask {
  task_id: string;
  thread_id: string;
  status: string;
  decision?: { decision?: string; feedback?: string | null } | null;
  created_at: string;
  updated_at: string;
  request: {
    action: string;
    risk_level: string;
    priority?: "low" | "normal" | "high" | "urgent";
    priority_reasons?: Array<{ code: string; label: string; source_memory_id?: string | null }>;
    reason_codes: string[];
    payload: {
      to: string;
      subject: string;
      body?: string | null;
    };
    original_email?: {
      from: string;
      from_name?: string | null;
      subject: string;
      body: string;
    };
    used_memories: string[];
    draft_warning?: string | null;
    draft_citations?: DraftCitation[];
    memory_evidence?: Array<{
      memory_id: string;
      memory_type: string;
      content: string;
      score?: number;
      source_type: string;
      source_id: string;
      status?: string;
      evidence_group?: "relevant" | "general_preference" | "background_rule";
      match_reason?: "same_contact" | "related_topic" | "general_preference" | "background_rule";
      contact_match?: boolean;
    }>;
    detected_tasks?: DetectedTask[];
    plan?: ActionPlan;
  };
}

export interface MemoryRecord {
  memory_id: string;
  user_id: string;
  account_id?: string | null;
  memory_type: string;
  content: string;
  source_type: string;
  source_id: string;
  confidence: number;
  importance: number;
  status: string;
  version: number;
  evidence_count: number;
  structured_value: Record<string, unknown>;
  fingerprint?: string | null;
  valid_from?: string | null;
  valid_to?: string | null;
  created_at: string;
  updated_at: string;
  score?: number;
}

export interface ApprovalDecision {
  decision: "approve" | "reject";
  edited_draft?: string;
  feedback?: string;
}

export interface CalendarEvent {
  event_id?: string;
  provider?: string;
  title: string;
  start_at: string;
  end_at: string;
  timezone: string;
  attendees: string[];
  description: string;
}

export interface CalendarApproval {
  task_id: string;
  source_id: string;
  source_thread_id?: string | null;
  action: "create" | "update" | "delete";
  event_id?: string | null;
  status: string;
  decision?: { decision?: string; feedback?: string | null } | null;
  created_at: string;
  updated_at: string;
  event: CalendarEvent;
}
