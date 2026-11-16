import type {
  AgentRun,
  AgentRunPage,
  ApprovalDecision,
  ApprovalTask,
  CalendarApproval,
  CalendarEvent,
  MailAccountStatus,
  ApiSummary,
  MemoryPage,
  MemoryRecord,
  MessagePage,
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

function calendarEventInput(event?: CalendarEvent) {
  if (!event) return undefined;
  return {
    title: event.title,
    start_at: event.start_at,
    end_at: event.end_at,
    timezone: event.timezone,
    attendees: event.attendees,
    description: event.description,
  };
}

export const api = {
  account: () => request<MailAccountStatus>("/api/mail/account"),
  bindMail: (provider: "qq" | "163" | "126" | "yeah", emailAddress: string, authorizationCode: string) =>
    request<MailAccountStatus>("/api/mail/account", {
      method: "POST",
      body: JSON.stringify({
        provider,
        email_address: emailAddress,
        authorization_code: authorizationCode,
      }),
    }),
  activateMailAccount: (accountId: string) => request<MailAccountStatus>("/api/mail/account/activate", { method: "POST", body: JSON.stringify({ account_id: accountId }) }),
  unbindQQ: () =>
    request<void>("/api/mail/account", { method: "DELETE" }),
  testQQ: () =>
    request<{ ok: boolean; provider: string }>("/api/mail/account/test", {
      method: "POST",
    }),
  syncQQ: () =>
    request<SyncResult>("/api/mail/sync", { method: "POST" }),
  messages: (query = "", offset = 0, limit = 12) => {
    const parameters = new URLSearchParams({
      query,
      offset: String(offset),
      limit: String(limit),
    });
    return request<MessagePage>(`/api/messages?${parameters.toString()}`);
  },
  summary: () => request<ApiSummary>("/api/summary"),
  runs: (offset = 0, limit = 20) =>
    request<AgentRunPage>(`/api/runs?offset=${offset}&limit=${limit}`),
  approvals: () => request<ApprovalTask[]>("/api/approvals"),
  memories: (offset = 0, limit = 50) =>
    request<MemoryPage>(`/api/memories?offset=${offset}&limit=${limit}`),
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
  calendarEvents: () => request<CalendarEvent[]>("/api/calendar/events"),
  calendarFreeSlots: (start: string, end: string, durationMinutes: number) => {
    const parameters = new URLSearchParams({ start, end, duration_minutes: String(durationMinutes) });
    return request<Array<{ start_at: string; end_at: string }>>(`/api/calendar/free-slots?${parameters.toString()}`);
  },
  calendarApprovals: () =>
    request<CalendarApproval[]>("/api/calendar/approvals"),
  proposeCalendar: (
    action: "create" | "update" | "delete",
    event?: CalendarEvent,
    eventId?: string,
  ) =>
    request<CalendarApproval>("/api/calendar/proposals", {
      method: "POST",
      body: JSON.stringify({ action, event: calendarEventInput(event), event_id: eventId }),
    }),
  decideCalendar: (
    taskId: string,
    decision: "approve" | "reject",
    event?: CalendarEvent,
    feedback?: string,
  ) =>
    request<Record<string, unknown>>(`/api/calendar/approvals/${taskId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, event: calendarEventInput(event), feedback }),
    }),
  run: (threadId: string) => request<AgentRun>(`/api/runs/${threadId}`),
  startRun: (emailId: string, reprocess = false) =>
    request<AgentRun>("/api/runs", {
      method: "POST",
      body: JSON.stringify({ email_id: emailId, reprocess }),
    }),
  decide: (threadId: string, decision: ApprovalDecision) =>
    request<AgentRun>(`/api/approvals/${threadId}/decision`, {
      method: "POST",
      body: JSON.stringify(decision),
    }),
};
