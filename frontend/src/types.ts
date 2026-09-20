export type Page = "inbox" | "detail" | "approvals" | "memories" | "trace";

export interface MailMessage {
  message_id: string;
  from: string;
  from_name?: string;
  to?: string[];
  subject: string;
  body: string;
}

export interface TraceEvent {
  node: string;
  status: string;
  [key: string]: unknown;
}

export interface AgentState {
  thread_id: string;
  classification?: "IGNORE" | "NOTIFY" | "DRAFT" | "ESCALATE";
  risk_level?: "low" | "medium" | "high";
  draft?: string;
  execution_result?: {
    executed: boolean;
    status: string;
    message_id?: string | null;
  };
  trace_events?: TraceEvent[];
  [key: string]: unknown;
}

export interface AgentRun {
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
  request: {
    action: string;
    risk_level: string;
    reason_codes: string[];
    payload: {
      to: string;
      subject: string;
      body?: string | null;
    };
    used_memories: string[];
  };
}

export interface MemoryRecord {
  memory_id: string;
  memory_type: string;
  content: string;
  source_type: string;
  confidence: number;
  status: string;
}

export interface ApprovalDecision {
  decision: "approve" | "reject";
  edited_draft?: string;
  feedback?: string;
}

