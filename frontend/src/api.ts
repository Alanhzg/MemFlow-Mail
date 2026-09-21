import type {
  AgentRun,
  ApprovalDecision,
  ApprovalTask,
  MailMessage,
  MailAccountStatus,
  MemoryRecord,
  SyncResult,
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
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export const api = {
  account: () => request<MailAccountStatus>("/api/mail/account"),
  bindQQ: (emailAddress: string, authorizationCode: string) =>
    request<MailAccountStatus>("/api/mail/account", {
      method: "POST",
      body: JSON.stringify({
        email_address: emailAddress,
        authorization_code: authorizationCode,
      }),
    }),
  unbindQQ: () =>
    request<void>("/api/mail/account", { method: "DELETE" }),
  testQQ: () =>
    request<{ ok: boolean; provider: string }>("/api/mail/account/test", {
      method: "POST",
    }),
  syncQQ: () =>
    request<SyncResult>("/api/mail/sync", { method: "POST" }),
  messages: () => request<MailMessage[]>("/api/messages"),
  runs: () => request<AgentRun[]>("/api/runs"),
  approvals: () => request<ApprovalTask[]>("/api/approvals"),
  memories: () => request<MemoryRecord[]>("/api/memories"),
  createMemory: (memoryType: "semantic" | "procedural", content: string, scope: "account" | "global") =>
    request<MemoryRecord>("/api/memories", {
      method: "POST",
      body: JSON.stringify({ memory_type: memoryType, content, scope }),
    }),
  updateMemory: (
    memoryId: string,
    change: { content?: string; status?: "active" | "candidate" | "inactive" | "archived"; importance?: number },
  ) =>
    request<MemoryRecord>(`/api/memories/${memoryId}`, {
      method: "PATCH",
      body: JSON.stringify(change),
    }),
  deleteMemory: (memoryId: string) =>
    request<void>(`/api/memories/${memoryId}`, { method: "DELETE" }),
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
