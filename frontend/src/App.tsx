import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "./api";
import { approvalDecision } from "./drafts";
import PageGuide from "./components/PageGuide";
import Icon, { type IconName } from "./components/Icon";
import AccountPanel, { type ConnectionFeedback } from "./pages/AccountPanel";
import ApprovalList from "./pages/ApprovalList";
import CalendarPanel from "./pages/CalendarPanel";
import InboxPanel from "./pages/InboxPanel";
import MailDetailPanel from "./pages/MailDetailPanel";
import MemoryPanel from "./pages/MemoryPanel";
import TracePanel from "./pages/TracePanel";
import type {
  AgentRun,
  AgentRunSummary,
  ApiSummary,
  ApprovalTask,
  CalendarApproval,
  CalendarEvent,
  MailAccountStatus,
  MailMessage,
  MessagePage,
  MemoryRecord,
  Page,
} from "./types";

const navigation: Array<{ id: Page; label: string; hint: string; icon: IconName }> = [
  { id: "account", label: "邮箱连接", hint: "绑定与同步", icon: "account" },
  { id: "inbox", label: "收件箱", hint: "智能优先队列", icon: "inbox" },
  { id: "detail", label: "邮件详情", hint: "阅读与处理", icon: "mail" },
  { id: "approvals", label: "审批中心", hint: "最后决定权", icon: "approval" },
  { id: "calendar", label: "日历", hint: "承诺与安排", icon: "calendar" },
  { id: "memories", label: "长期记忆", hint: "偏好与规则", icon: "memory" },
  { id: "trace", label: "执行轨迹", hint: "过程与依据", icon: "trace" },
];

const pageCopy: Record<Page, string> = {
  account: "安全连接邮箱，在本机完成同步与诊断",
  inbox: "让重要邮件先浮上来",
  detail: "读懂来信，再决定下一步",
  approvals: "在外部操作发生前，保留最后决定权",
  calendar: "把邮件里的时间承诺，变成可确认的安排",
  memories: "让偏好有来源、有边界，也能随时撤回",
  trace: "看清每一次判断、工具选择与最终结果",
};

export default function App() {
  const [page, setPage] = useState<Page>("inbox");
  const [messagePage, setMessagePage] = useState<MessagePage>({ items: [], total: 0, offset: 0, limit: 12, has_more: false });
  const messages: MailMessage[] = messagePage.items;
  const [appliedMessageQuery, setAppliedMessageQuery] = useState("");
  const appliedMessageQueryRef = useRef("");
  const [messageLoading, setMessageLoading] = useState(false);
  const [account, setAccount] = useState<MailAccountStatus>({ connected: false, provider: "mock" });
  const [summary, setSummary] = useState<ApiSummary>({ pending_approvals: 0, pending_calendar: 0 });
  // 计数变化时自增，用来触发当前页重新拉取；页面切换也会触发。
  const [reloadToken, setReloadToken] = useState(0);
  const [runs, setRuns] = useState<AgentRunSummary[]>([]);
  const [runDetails, setRunDetails] = useState<Record<string, AgentRun>>({});
  const [runTotal, setRunTotal] = useState(0);
  const [runLoading, setRunLoading] = useState(false);
  const [approvals, setApprovals] = useState<ApprovalTask[]>([]);
  const [calendarApprovals, setCalendarApprovals] = useState<CalendarApproval[]>([]);
  const [calendarEvents, setCalendarEvents] = useState<CalendarEvent[]>([]);
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [memoryTotal, setMemoryTotal] = useState(0);
  const [memoryLoading, setMemoryLoading] = useState(false);
  const [selectedEmailId, setSelectedEmailId] = useState("");
  const [selectedRunId, setSelectedRunId] = useState("");
  const [busy, setBusy] = useState(false);
  const [streaming, setStreaming] = useState<{
    active: boolean;
    nodes: string[];
    draft: string;
    startedAt: number;
    firstTokenMs: number | null;
  }>({ active: false, nodes: [], draft: "", startedAt: 0, firstTokenMs: null });
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [helpOpen, setHelpOpen] = useState(false);
  const [connectionFeedback, setConnectionFeedback] = useState<ConnectionFeedback | null>(null);

  const loadMessages = useCallback(async (query: string) => {
    const next = await api.messages(query, 0, 12);
    setMessagePage(next);
    setSelectedEmailId((current) =>
      next.items.some((message) => message.message_id === current)
        ? current
        : next.items[0]?.message_id || "",
    );
    return next;
  }, []);

  const loadRuns = useCallback(async () => {
    const next = await api.runs(0, 20);
    setRuns(next.items);
    setRunTotal(next.total);
    setSelectedRunId((current) =>
      next.items.some((run) => run.thread_id === current)
        ? current
        : next.items[0]?.thread_id || "",
    );
    return next;
  }, []);

  const loadApprovals = useCallback(async () => {
    const next = await api.approvals();
    setApprovals(next);
    return next;
  }, []);

  const loadCalendar = useCallback(async () => {
    const [nextApprovals, nextEvents] = await Promise.all([
      api.calendarApprovals(),
      api.calendarEvents(),
    ]);
    setCalendarApprovals(nextApprovals);
    setCalendarEvents(nextEvents);
    return nextEvents;
  }, []);

  const loadMemories = useCallback(async () => {
    const next = await api.memories(0, 50);
    setMemories(next.items);
    setMemoryTotal(next.total);
    return next;
  }, []);

  /**
   * 按当前页面拉取所需数据。
   *
   * 侧边栏的徽标来自轻量的 /api/summary，所以即使不在审批或日历页面，
   * 待办数量也是准确的；其余数据只在对应页面加载，避免每次操作都把
   * 邮件列表、记忆和日历一起取一遍。
   */
  const loadPage = useCallback(async (target: Page, showFeedback = false) => {
    if (showFeedback) {
      setRefreshing(true);
      setNotice("");
    }
    const needsMessages = target === "inbox" || target === "detail";
    const needsRuns = target === "inbox" || target === "detail" || target === "trace";
    try {
      const [nextAccount, nextSummary] = await Promise.all([
        api.account(),
        api.summary(),
        needsMessages ? loadMessages(appliedMessageQueryRef.current) : null,
        needsRuns ? loadRuns() : null,
        target === "approvals" ? loadApprovals() : null,
        target === "calendar" ? loadCalendar() : null,
        target === "memories" ? loadMemories() : null,
      ]);
      setAccount(nextAccount);
      setSummary(nextSummary);
      setError("");
      if (showFeedback) {
        setNotice(`数据已刷新 · ${new Date().toLocaleTimeString("zh-CN", { hour12: false })}`);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "无法连接 FastAPI");
    } finally {
      if (showFeedback) setRefreshing(false);
    }
  }, [loadMessages, loadRuns, loadApprovals, loadCalendar, loadMemories]);

  const reload = useCallback(() => setReloadToken((current) => current + 1), []);

  useEffect(() => {
    void loadPage(page);
    // 依赖只有页面和显式的重载令牌，避免每次渲染都发请求。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [page, reloadToken]);

  const selectedMessage = useMemo(
    () => messages.find((message) => message.message_id === selectedEmailId),
    [messages, selectedEmailId],
  );
  // 列表只返回摘要，实际用到的运行记录按 thread_id 单独取完整状态。
  const loadRunDetail = useCallback(async (threadId: string) => {
    if (!threadId) return;
    try {
      const detail = await api.run(threadId);
      setRunDetails((current) => ({ ...current, [detail.thread_id]: detail }));
    } catch {
      // 详情获取失败不影响列表展示，保持摘要视图即可。
    }
  }, []);

  const selectedEmailRunId = useMemo(
    () => runs.find((run) => run.email_id === selectedEmailId)?.thread_id ?? "",
    [runs, selectedEmailId],
  );

  useEffect(() => {
    if (selectedRunId) void loadRunDetail(selectedRunId);
  }, [selectedRunId, loadRunDetail]);

  useEffect(() => {
    if (selectedEmailRunId) void loadRunDetail(selectedEmailRunId);
  }, [selectedEmailRunId, loadRunDetail]);

  const selectedRun = runDetails[selectedRunId];
  const selectedEmailRun = runDetails[selectedEmailRunId];

  async function startRun() {
    if (!selectedEmailId) return;
    setBusy(true);
    setStreaming({
      active: true,
      nodes: [],
      draft: "",
      startedAt: Date.now(),
      firstTokenMs: null,
    });
    let threadId = "";
    let failed: string | null = null;
    try {
      await api.startRunStream(
        selectedEmailId,
        selectedEmailRun?.status === "completed",
        (event) => {
          if (event.type === "started") {
            threadId = event.thread_id;
          } else if (event.type === "node") {
            setStreaming((current) => ({
              ...current,
              nodes: [...current.nodes, event.node],
            }));
          } else if (event.type === "draft_delta") {
            setStreaming((current) => ({
              ...current,
              draft: current.draft + event.value,
              firstTokenMs:
                current.firstTokenMs ?? Date.now() - current.startedAt,
            }));
          } else if (event.type === "draft_reset") {
            setStreaming((current) => ({ ...current, draft: "" }));
          } else if (event.type === "interrupt") {
            threadId = event.thread_id;
          } else if (event.type === "done") {
            threadId = event.thread_id;
          } else if (event.type === "error") {
            failed = event.detail;
          }
        },
      );
      if (failed) throw new Error(failed);
      if (threadId) setSelectedRunId(threadId);
      const elapsed = Date.now() - streaming.startedAt;
      setNotice(`处理完成 · ${(elapsed / 1000).toFixed(1)}s`);
      setPage("approvals");
      reload();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "启动失败");
    } finally {
      setBusy(false);
      setStreaming((current) => ({ ...current, active: false }));
    }
  }

  async function decide(task: ApprovalTask, approved: boolean, draft: string, feedback: string) {
    setBusy(true);
    try {
      await api.decide(task.thread_id, approvalDecision(task, approved, draft, feedback));
      setSelectedRunId(task.thread_id);
      setPage("trace");
      reload();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "审批失败");
    } finally {
      setBusy(false);
    }
  }

  async function bindQQ(provider: "qq" | "163" | "126" | "yeah", emailAddress: string, authorizationCode: string) {
    setBusy(true);
    setConnectionFeedback(null);
    try {
      await api.bindMail(provider, emailAddress, authorizationCode);
      reload();
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "绑定失败");
    } finally {
      setBusy(false);
    }
  }

  async function activateMailAccount(accountId: string) {
    setBusy(true);
    try {
      await api.activateMailAccount(accountId);
      reload();
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "切换邮箱失败");
    } finally {
      setBusy(false);
    }
  }

  async function syncQQ() {
    setBusy(true);
    try {
      await api.syncQQ();
      setPage("inbox");
      reload();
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
      reload();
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

  async function loadMoreRuns() {
    if (runs.length >= runTotal) return;
    setRunLoading(true);
    try {
      const next = await api.runs(runs.length, 20);
      setRuns((current) => [...current, ...next.items]);
      setRunTotal(next.total);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "加载更多运行记录失败");
    } finally {
      setRunLoading(false);
    }
  }

  async function loadMoreMemories() {
    if (memories.length >= memoryTotal) return;
    setMemoryLoading(true);
    try {
      const next = await api.memories(memories.length, 50);
      setMemories((current) => [...current, ...next.items]);
      setMemoryTotal(next.total);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "加载更多记忆失败");
    } finally {
      setMemoryLoading(false);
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
      reload();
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
          <div><strong>MemFlow Mail</strong><span>Personal agent</span></div>
        </div>
        <nav aria-label="主导航">
          {navigation.map((item) => (
            <button key={item.id} data-page={item.id} className={page === item.id ? "nav-active" : ""} onClick={() => setPage(item.id)}>
              <Icon name={item.icon} /><span><strong>{item.label}</strong><small>{item.hint}</small></span>
              {item.id === "approvals" && summary.pending_approvals > 0 && <b>{summary.pending_approvals}</b>}
              {item.id === "calendar" && summary.pending_calendar > 0 && <b>{summary.pending_calendar}</b>}
            </button>
          ))}
        </nav>
        <div className="connection">
          <span>模型与账户</span>
          <div><i /><strong>{account.model === "deepseek" ? "DeepSeek 已就绪" : "本地模型已就绪"}</strong></div>
          <small>{account.connected ? account.email_address ?? "QQ 邮箱已连接" : "Mock 演示账户"}</small>
        </div>
      </aside>

      <main className={`main-content page-${page}`}>
        <header className="topbar">
          <div><h1>{navigation.find((item) => item.id === page)?.label}</h1><p>{pageCopy[page]}</p></div>
          <div className="topbar-actions"><button className="secondary icon-button-with-label" onClick={() => setHelpOpen((current) => !current)}><Icon name="sparkle" />{helpOpen ? "收起指引" : "页面指引"}</button><button className="secondary icon-button-with-label" disabled={refreshing} aria-busy={refreshing} onClick={() => void loadPage(page, true)}><Icon name="refresh" />{refreshing ? "刷新中…" : "刷新"}</button></div>
        </header>
        {error && <div className="alert">{error}<button onClick={() => setError("")}>×</button></div>}
        {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice("")}>×</button></div>}
        {streaming.active && (
          <section className="stream-panel" data-testid="stream-panel">
            <header>
              <span className="stream-dot" />
              <strong>
                {streaming.draft
                  ? "正在生成回复草稿…"
                  : streaming.nodes.length
                    ? "正在分析邮件…"
                    : "正在启动处理…"}
              </strong>
              <span className="stream-metrics">
                {streaming.nodes.length} 个节点
                {streaming.firstTokenMs !== null && ` · 首字 ${streaming.firstTokenMs}ms`}
              </span>
            </header>
            <div className="stream-nodes">
              {streaming.nodes.map((node, index) => (
                <span key={`${node}-${index}`} className="stream-node">
                  {node}
                </span>
              ))}
            </div>
            {streaming.draft && (
              <div className="stream-draft">
                {streaming.draft}
                <span className="stream-caret" />
              </div>
            )}
          </section>
        )}
        {helpOpen && <PageGuide page={page} />}

        {page === "account" && <AccountPanel account={account} busy={busy} connectionFeedback={connectionFeedback} onBind={bindQQ} onActivate={activateMailAccount} onTest={testQQ} onSync={syncQQ} onUnbind={unbindQQ} />}
        {page === "inbox" && <InboxPanel connected={account.connected} messages={messages} total={messagePage.total} hasMore={messagePage.has_more} appliedQuery={appliedMessageQuery} loading={messageLoading} selectedEmailId={selectedEmailId} selectedMessage={selectedMessage} selectedEmailRun={selectedEmailRun} runs={runs} approvalsCount={summary.pending_approvals} busy={busy} onSearch={searchMessages} onLoadMore={loadMoreMessages} onSelect={setSelectedEmailId} onOpenDetail={() => setPage("detail")} onStart={startRun} />}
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
            total={memoryTotal}
            loading={memoryLoading}
            onLoadMore={loadMoreMemories}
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

        {page === "trace" && <TracePanel runs={runs} total={runTotal} loading={runLoading} selectedRunId={selectedRunId} selectedRun={selectedRun} onSelect={setSelectedRunId} onLoadMore={loadMoreRuns} />}
      </main>
    </div>
  );
}
