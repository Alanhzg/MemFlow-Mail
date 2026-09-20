import type {
  AgentRun,
  ApprovalDecision,
  ApprovalTask,
  MailMessage,
  MemoryRecord,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as { detail?: string };
    throw new Error(body.detail ?? `请求失败：${response.status}`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  messages: () => request<MailMessage[]>("/api/messages"),
  runs: () => request<AgentRun[]>("/api/runs"),
  approvals: () => request<ApprovalTask[]>("/api/approvals"),
  memories: () => request<MemoryRecord[]>("/api/memories"),
  startRun: (emailId: string) =>
    request<AgentRun>("/api/runs", {
      method: "POST",
      body: JSON.stringify({ email_id: emailId }),
    }),
  decide: (threadId: string, decision: ApprovalDecision) =>
    request<AgentRun>(`/api/approvals/${threadId}/decision`, {
      method: "POST",
      body: JSON.stringify(decision),
    }),
};

