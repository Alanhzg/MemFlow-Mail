import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import { approvalDecision } from "./drafts";
import PageGuide from "./components/PageGuide";
import AccountPanel, { type ConnectionFeedback } from "./pages/AccountPanel";
import ApprovalList from "./pages/ApprovalList";
import CalendarPanel from "./pages/CalendarPanel";
import InboxPanel from "./pages/InboxPanel";
import MailDetailPanel from "./pages/MailDetailPanel";
import MemoryPanel from "./pages/MemoryPanel";
import TracePanel from "./pages/TracePanel";
import type {
  AgentRun,
  ApprovalTask,
  CalendarApproval,
  CalendarEvent,
  MailAccountStatus,
  MailMessage,
  MessagePage,
  MemoryRecord,
  Page,
} from "./types";

const navigation: Array<{ id: Page; label: string; hint: string }> = [
  { id: "account", label: "邮箱连接", hint: "绑定 QQ 邮箱" },
  { id: "inbox", label: "收件箱", hint: "选择邮件" },
  { id: "detail", label: "邮件详情", hint: "启动处理" },
  { id: "approvals", label: "审批中心", hint: "人工确认" },
  { id: "calendar", label: "日程", hint: "建议与审批" },
  { id: "memories", label: "记忆", hint: "查看偏好" },
  { id: "trace", label: "执行轨迹", hint: "检查状态" },
];

export default function App() {
  const [page, setPage] = useState<Page>("inbox");
  const [messagePage, setMessagePage] = useState<MessagePage>({ items: [], total: 0, offset: 0, limit: 12, has_more: false });
  const messages: MailMessage[] = messagePage.items;
  const [appliedMessageQuery, setAppliedMessageQuery] = useState("");
  const appliedMessageQueryRef = useRef("");
  const [messageLoading, setMessageLoading] = useState(false);
  const [account, setAccount] = useState<MailAccountStatus>({ connected: false, provider: "mock" });
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [approvals, setApprovals] = useState<ApprovalTask[]>([]);
  const [calendarApprovals, setCalendarApprovals] = useState<CalendarApproval[]>([]);
  const [calendarEvents, setCalendarEvents] = useState<CalendarEvent[]>([]);
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [selectedEmailId, setSelectedEmailId] = useState("");
  const [selectedRunId, setSelectedRunId] = useState("");
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [helpOpen, setHelpOpen] = useState(true);
  const [connectionFeedback, setConnectionFeedback] = useState<ConnectionFeedback | null>(null);

  const refresh = useCallback(async (showFeedback = false) => {
    if (showFeedback) {
      setRefreshing(true);
      setNotice("");
    }
    try {
      const [nextAccount, nextMessages, nextRuns, nextApprovals, nextMemories, nextCalendarApprovals, nextCalendarEvents] = await Promise.all([
        api.account(),
        api.messages(appliedMessageQueryRef.current, 0, 12),
        api.runs(),
        api.approvals(),
        api.memories(),
        api.calendarApprovals(),
        api.calendarEvents(),
      ]);
      setAccount(nextAccount);
      setMessagePage(nextMessages);
      setRuns(nextRuns);
      setApprovals(nextApprovals);
      setMemories(nextMemories);
      setCalendarApprovals(nextCalendarApprovals);
      setCalendarEvents(nextCalendarEvents);
      setSelectedEmailId((current) =>
        nextMessages.items.some((message) => message.message_id === current)
          ? current
          : nextMessages.items[0]?.message_id || "",
      );
      setSelectedRunId((current) =>
        nextRuns.some((run) => run.thread_id === current)
          ? current
          : nextRuns[0]?.thread_id || "",
      );
      setError("");
      if (showFeedback) {
        setNotice(`数据已刷新 · ${new Date().toLocaleTimeString("zh-CN", { hour12: false })}`);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "无法连接 FastAPI");
    } finally {
      if (showFeedback) setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const selectedMessage = useMemo(
    () => messages.find((message) => message.message_id === selectedEmailId),
    [messages, selectedEmailId],
  );
  const selectedRun = useMemo(
    () => runs.find((run) => run.thread_id === selectedRunId),
    [runs, selectedRunId],
  );
  const selectedEmailRun = useMemo(
    () => runs.find((run) => run.email_id === selectedEmailId),
    [runs, selectedEmailId],
  );

  async function startRun() {
    if (!selectedEmailId) return;
    setBusy(true);
    try {
      const run = await api.startRun(selectedEmailId, selectedEmailRun?.status === "completed");
      setSelectedRunId(run.thread_id);
      await refresh();
      const draftMetadata = run.state.draft_metadata as { warning?: string } | undefined;
      if (run.reused) setNotice(run.status === "pending_approval" ? "已有待审批任务，已打开原任务。" : "已打开这封邮件的现有处理结果。");
      else if (draftMetadata?.warning) setNotice(draftMetadata.warning);
      setPage(run.status === "pending_approval" ? "approvals" : "trace");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "启动失败");
    } finally {
      setBusy(false);
    }
  }

  async function decide(task: ApprovalTask, approved: boolean, draft: string, feedback: string) {
    setBusy(true);
    try {
      await api.decide(task.thread_id, approvalDecision(task, approved, draft, feedback));
      setSelectedRunId(task.thread_id);
      await refresh();
      setPage("trace");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "审批失败");
    } finally {
      setBusy(false);
    }
  }

  async function bindQQ(emailAddress: string, authorizationCode: string) {
    setBusy(true);
    setConnectionFeedback(null);
    try {
      await api.bindQQ(emailAddress, authorizationCode);
      await refresh();
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "绑定失败");
    } finally {
      setBusy(false);
    }
  }

  async function syncQQ() {
    setBusy(true);
    try {
      await api.syncQQ();
      await refresh();
      setPage("inbox");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "同步失败");
    } finally {
      setBusy(false);
    }
  }

  async function unbindQQ() {
    setBusy(true);
    try {
      await api.unbindQQ();
      setSelectedEmailId("");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "解绑失败");
    } finally {
      setBusy(false);
    }
  }

  async function loadMoreMessages() {
    if (!messagePage.has_more) return;
    setMessageLoading(true);
    try {
      const next = await api.messages(appliedMessageQuery, messages.length, messagePage.limit);
      setMessagePage({ ...next, items: [...messages, ...next.items], offset: 0 });
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "加载更多邮件失败");
    } finally {
      setMessageLoading(false);
    }
  }

  async function searchMessages(query: string) {
    const normalizedQuery = query.trim();
    setMessageLoading(true);
    try {
      const next = await api.messages(normalizedQuery, 0, messagePage.limit);
      appliedMessageQueryRef.current = normalizedQuery;
      setAppliedMessageQuery(normalizedQuery);
      setMessagePage(next);
      setSelectedEmailId(next.items[0]?.message_id ?? "");
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "搜索邮件失败");
    } finally {
      setMessageLoading(false);
    }
  }

  async function testQQ() {
    setBusy(true);
    setConnectionFeedback({ state: "testing", message: "正在验证 IMAP/SMTP 连接，不会发送邮件…" });
    try {
      const result = await api.testQQ();
      setConnectionFeedback({ state: "success", message: `连接测试成功：${result.provider.toUpperCase()} 收信与发信服务均可用。` });
      setError("");
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : "连接测试失败";
      setConnectionFeedback({ state: "error", message: `连接测试失败：${message}` });
    } finally {
      setBusy(false);
    }
  }
  async function runAction(
    action: () => Promise<unknown>,
    success: string,
    failure: string,
  ) {
    setBusy(true);
    try {
      await action();
      await refresh();
      setNotice(success);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : failure);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">M</div>
          <div><strong>MemFlow Mail</strong><span>Stage 4 · Calendar + Memory</span></div>
        </div>
        <nav>
          {navigation.map((item) => (
            <button key={item.id} data-page={item.id} className={page === item.id ? "nav-active" : ""} onClick={() => setPage(item.id)}>
              <span>{item.label}</span><small>{item.hint}</small>
              {item.id === "approvals" && approvals.length > 0 && <b>{approvals.length}</b>}
              {item.id === "calendar" && calendarApprovals.length > 0 && <b>{calendarApprovals.length}</b>}
            </button>
          ))}
        </nav>
        <div className="connection"><i />{account.connected ? "QQ 已连接" : "Mock 邮箱"} · {account.model === "deepseek" ? "DeepSeek" : "MockModel"}</div>
      </aside>

      <main>
        <header className="topbar">
          <div><p>PERSONAL EMAIL AGENT</p><h1>{navigation.find((item) => item.id === page)?.label}</h1></div>
          <div className="topbar-actions"><button className="secondary" onClick={() => setHelpOpen((current) => !current)}>{helpOpen ? "收起说明" : "使用说明"}</button><button className="secondary" disabled={refreshing} aria-busy={refreshing} onClick={() => void refresh(true)}>{refreshing ? "正在刷新…" : "刷新数据"}</button></div>
        </header>
        {error && <div className="alert">{error}<button onClick={() => setError("")}>×</button></div>}
        {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice("")}>×</button></div>}
        {helpOpen && <PageGuide page={page} />}

        {page === "account" && <AccountPanel account={account} busy={busy} connectionFeedback={connectionFeedback} onBind={bindQQ} onTest={testQQ} onSync={syncQQ} onUnbind={unbindQQ} />}
        {page === "inbox" && <InboxPanel connected={account.connected} messages={messages} total={messagePage.total} hasMore={messagePage.has_more} appliedQuery={appliedMessageQuery} loading={messageLoading} onSearch={searchMessages} onLoadMore={loadMoreMessages} onSelect={(messageId) => { setSelectedEmailId(messageId); setPage("detail"); }} />}
        {page === "detail" && <MailDetailPanel connected={account.connected} messages={messages} selectedEmailId={selectedEmailId} selectedMessage={selectedMessage} selectedEmailRun={selectedEmailRun} busy={busy} onSelect={setSelectedEmailId} onStart={startRun} />}
        {page === "approvals" && <ApprovalList tasks={approvals} busy={busy} onDecide={decide} />}

        {page === "calendar" && (
          <CalendarPanel
            approvals={calendarApprovals}
            events={calendarEvents}
            busy={busy}
            onFindFreeSlots={api.calendarFreeSlots}
            onPropose={(action, event, eventId) =>
              runAction(() => api.proposeCalendar(action, event, eventId), "日程操作已提交审批", "日程操作失败")
            }
            onDecide={(taskId, decision, event) =>
              runAction(() => api.decideCalendar(taskId, decision, event), decision === "approve" ? "日程操作已执行" : "日程建议已拒绝", "日程操作失败")
            }
          />
        )}

        {page === "memories" && (
          <MemoryPanel
            memories={memories}
            busy={busy}
            onCreate={(type, content, scope) =>
              runAction(() => api.createMemory(type, content, scope), "记忆已创建", "记忆操作失败")
            }
            onUpdate={(id, change) =>
              runAction(() => api.updateMemory(id, change), "记忆已更新", "记忆操作失败")
            }
            onDelete={(id) =>
              runAction(() => api.deleteMemory(id), "记忆已删除", "记忆操作失败")
            }
          />
        )}

        {page === "trace" && <TracePanel runs={runs} selectedRunId={selectedRunId} selectedRun={selectedRun} onSelect={setSelectedRunId} />}
      </main>
    </div>
  );
}
