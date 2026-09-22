import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import type {
  AgentRun,
  ApprovalTask,
  CalendarApproval,
  CalendarEvent,
  MailAccountStatus,
  MailMessage,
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

const pageGuides: Record<Page, { purpose: string; steps: string[]; note: string }> = {
  account: {
    purpose: "连接你的 QQ 邮箱，并把未读邮件同步到本机数据库。",
    steps: ["填写 QQ 邮箱和客户端授权码", "验证绑定", "点击“同步未读邮件”"],
    note: "授权码不是 QQ 登录密码；同步和连接测试都不会发送邮件。",
  },
  inbox: {
    purpose: "查看已经同步到本机的邮件，并选择一封交给智能体处理。",
    steps: ["找到要处理的邮件", "点击“查看并处理”", "确认正文后启动处理"],
    note: "这里只是选择邮件，不会自动回复或发送。",
  },
  detail: {
    purpose: "让 LangGraph 分类邮件、检索相关记忆，并在需要时生成回复草稿。",
    steps: ["确认选中的邮件", "点击“开始分析并生成草稿”", "前往审批中心检查结果"],
    note: "启动处理不会直接发送邮件；只有你在审批中心批准后才可能发送。",
  },
  approvals: {
    purpose: "在任何真实发送前，由你检查、修改并最终决定是否发送。",
    steps: ["普通邮件检查模型草稿；高风险邮件由你手写回复", "按需要填写反馈", "选择发送、仅标记已处理或暂不处理"],
    note: "高风险邮件绝不会自动发送；只有你亲自填写正文并点击“发送我写的回复”才会发送。",
  },
  calendar: {
    purpose: "用月历查看每天的会议和安排，并处理邮件识别出的日程建议。",
    steps: ["点击月历中的日期查看当天安排", "检查待审批建议的标题和时间", "批准后才会写入日历"],
    note: "查询日程可以直接执行；创建、修改和删除始终需要你明确批准。",
  },
  memories: {
    purpose: "告诉系统你的长期偏好和处理规则，也可以管理系统从反馈中学到的内容。",
    steps: ["新增“回复偏好”或“处理规则”", "选择只用于当前邮箱还是全部邮箱", "定期检查、修改或停用"],
    note: "“待观察”表示系统只看到过少量证据，不会把它当成完全确定的偏好。",
  },
  trace: {
    purpose: "查看一次处理经过了哪些节点，以及最终分类、风险和执行结果。",
    steps: ["选择一次运行记录", "查看节点顺序", "需要排查时展开完整结构化状态"],
    note: "这里展示程序状态和结果，不展示模型的隐藏思维过程。",
  },
};

function Badge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: string }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export default function App() {
  const [page, setPage] = useState<Page>("inbox");
  const [messages, setMessages] = useState<MailMessage[]>([]);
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

  const refresh = useCallback(async (showFeedback = false) => {
    if (showFeedback) {
      setRefreshing(true);
      setNotice("");
    }
    try {
      const [nextAccount, nextMessages, nextRuns, nextApprovals, nextMemories, nextCalendarApprovals, nextCalendarEvents] = await Promise.all([
        api.account(),
        api.messages(),
        api.runs(),
        api.approvals(),
        api.memories(),
        api.calendarApprovals(),
        api.calendarEvents(),
      ]);
      setAccount(nextAccount);
      setMessages(nextMessages);
      setRuns(nextRuns);
      setApprovals(nextApprovals);
      setMemories(nextMemories);
      setCalendarApprovals(nextCalendarApprovals);
      setCalendarEvents(nextCalendarEvents);
      setSelectedEmailId((current) =>
        nextMessages.some((message) => message.message_id === current)
          ? current
          : nextMessages[0]?.message_id || "",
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
      if (draftMetadata?.warning) setNotice(draftMetadata.warning);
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
      const original = task.request.payload.body ?? "";
      await api.decide(task.thread_id, {
        decision: approved ? "approve" : "reject",
        ...(approved && draft !== original ? { edited_draft: draft } : {}),
        ...(feedback ? { feedback } : {}),
      });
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

  async function changeMemory(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    try {
      await action();
      await refresh();
      setNotice(success);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "记忆操作失败");
    } finally {
      setBusy(false);
    }
  }

  async function changeCalendar(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    try {
      await action();
      await refresh();
      setNotice(success);
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "日程操作失败");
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
            <button key={item.id} className={page === item.id ? "nav-active" : ""} onClick={() => setPage(item.id)}>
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

        {page === "account" && (
          <AccountPanel
            account={account}
            busy={busy}
            onBind={bindQQ}
            onSync={syncQQ}
            onUnbind={unbindQQ}
          />
        )}

        {page === "inbox" && (
          <section className="stack">
            <div className="intro"><h2>{account.connected ? "QQ 未读邮件" : "合成邮件队列"}</h2><p>{account.connected ? "点击“同步邮件”后，新的未读邮件会安全保存到本地并自动去重。" : "尚未绑定 QQ 邮箱，当前显示 Mock Mail Provider 的合成数据。"}</p></div>
            <div className="card-grid">
              {messages.map((message) => (
                <article className="mail-card" key={message.message_id}>
                  <div className="mail-meta"><Badge>{message.message_id}</Badge><span>{message.from}</span></div>
                  <h3>{message.subject}</h3><p>{message.body}</p>
                  <button className="primary" onClick={() => { setSelectedEmailId(message.message_id); setPage("detail"); }}>查看并处理</button>
                </article>
              ))}
            </div>
          </section>
        )}

        {page === "detail" && (
          <section className="panel detail-panel">
            <label>选择邮件<select value={selectedEmailId} onChange={(event) => setSelectedEmailId(event.target.value)}>{messages.map((message) => <option key={message.message_id} value={message.message_id}>{message.subject}</option>)}</select></label>
            {selectedMessage && <><div className="message-heading"><div><span>FROM</span><strong>{selectedMessage.from_name ?? selectedMessage.from}</strong></div><Badge tone="info">{account.connected ? "QQ 邮箱" : "Mock 邮件"}</Badge></div><h2>{selectedMessage.subject}</h2><div className="message-body">{selectedMessage.body}</div>{(selectedMessage.attachments?.length ?? 0) > 0 && <div className="reason-row">{selectedMessage.attachments?.map((item) => <Badge key={item.filename}>附件：{item.filename} · {item.size} B</Badge>)}</div>}<p className="action-hint">下一步会分析邮件并生成草稿，但不会直接发送。</p><button className="primary wide" disabled={busy} onClick={() => void startRun()}>{busy ? "正在分析并生成草稿…" : selectedEmailRun?.status === "pending_approval" ? "查看待审批流程" : selectedEmailRun?.status === "completed" ? "明确重新处理此邮件" : "开始分析并生成草稿"}</button></>}
          </section>
        )}

        {page === "approvals" && <ApprovalList tasks={approvals} busy={busy} onDecide={decide} />}

        {page === "calendar" && (
          <CalendarPanel
            approvals={calendarApprovals}
            events={calendarEvents}
            busy={busy}
            onPropose={(action, event, eventId) =>
              changeCalendar(() => api.proposeCalendar(action, event, eventId), "日程操作已提交审批")
            }
            onDecide={(taskId, decision, event) =>
              changeCalendar(() => api.decideCalendar(taskId, decision, event), decision === "approve" ? "日程操作已执行" : "日程建议已拒绝")
            }
          />
        )}

        {page === "memories" && (
          <MemoryPanel
            memories={memories}
            busy={busy}
            onCreate={(type, content, scope) =>
              changeMemory(() => api.createMemory(type, content, scope), "记忆已创建")
            }
            onUpdate={(id, change) =>
              changeMemory(() => api.updateMemory(id, change), "记忆已更新")
            }
            onDelete={(id) =>
              changeMemory(() => api.deleteMemory(id), "记忆已删除")
            }
          />
        )}

        {page === "trace" && (
          <section className="panel"><div className="section-heading"><div><h2>执行轨迹</h2><p>只展示结构化节点结果，不展示模型隐藏思维链。</p></div><select value={selectedRunId} onChange={(event) => setSelectedRunId(event.target.value)}>{runs.map((run) => <option key={run.thread_id} value={run.thread_id}>{run.thread_id}</option>)}</select></div>
            {!selectedRun ? <div className="empty">尚无运行记录</div> : <><div className="summary-row"><Badge tone="info">{selectedRun.classification ?? "—"}</Badge><Badge tone={selectedRun.risk_level === "high" ? "danger" : "warning"}>{selectedRun.risk_level ?? "—"}</Badge><Badge tone={selectedRun.status === "completed" ? "success" : "warning"}>{selectedRun.status}</Badge></div><div className="timeline">{(selectedRun.state.trace_events ?? []).map((event, index) => <div className="timeline-item" key={`${event.node}-${index}`}><span>{index + 1}</span><div><strong>{event.node}</strong><small>{event.status}</small></div></div>)}</div><details><summary>完整结构化状态</summary><pre>{JSON.stringify(selectedRun.state, null, 2)}</pre></details></>}
          </section>
        )}
      </main>
    </div>
  );
}

function PageGuide({ page }: { page: Page }) {
  const guide = pageGuides[page];
  return <section className="page-guide" aria-label="当前页面使用说明">
    <div><span className="guide-icon">?</span><div><strong>这个页面做什么？</strong><p>{guide.purpose}</p></div></div>
    <ol>{guide.steps.map((step) => <li key={step}>{step}</li>)}</ol>
    <p className="guide-note">{guide.note}</p>
  </section>;
}

function AccountPanel({ account, busy, onBind, onSync, onUnbind }: { account: MailAccountStatus; busy: boolean; onBind: (email: string, code: string) => Promise<void>; onSync: () => Promise<void>; onUnbind: () => Promise<void> }) {
  const [email, setEmail] = useState("");
  const [authorizationCode, setAuthorizationCode] = useState("");

  if (account.connected) {
    return <section className="panel account-panel"><div className="section-heading"><div><h2>QQ 邮箱已连接</h2><p>{account.email_address}</p></div><Badge tone={account.status === "error" ? "danger" : "success"}>{account.status ?? "connected"}</Badge></div><div className="account-details"><div><span>同步状态</span><strong>{account.sync?.status ?? "idle"}</strong></div><div><span>草稿模型</span><strong>{account.model === "deepseek" ? "DeepSeek" : "MockModel"}</strong></div><div><span>上次同步</span><strong>{account.sync?.last_synced_at ?? "—"}</strong></div></div>{account.last_error && <div className="alert">{account.last_error}</div>}<p className="security-note">授权码已加密保存在本机。连接测试不会发送邮件；真实回复只有在审批中心批准后才会发送。</p><div className="actions"><button className="secondary danger" disabled={busy} onClick={() => void onUnbind()}>解绑并删除凭据</button><button className="primary" disabled={busy} onClick={() => void onSync()}>{busy ? "同步中…" : "同步未读邮件"}</button></div></section>;
  }

  return <section className="panel account-panel"><div className="section-heading"><div><h2>绑定一个 QQ 邮箱</h2><p>请使用 QQ 邮箱生成的客户端授权码，不要填写 QQ 登录密码。</p></div><Badge tone="info">单账户</Badge></div><label>QQ 邮箱地址<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="example@qq.com" autoComplete="email" /></label><label>客户端授权码<input type="password" value={authorizationCode} onChange={(event) => setAuthorizationCode(event.target.value)} placeholder="不是 QQ 登录密码" autoComplete="new-password" /></label><p className="security-note">点击绑定时只执行 IMAP/SMTP 登录与 NOOP 检查，不会发送测试邮件。验证成功后授权码才会加密保存。</p><button className="primary wide" disabled={busy || !email || !authorizationCode} onClick={async () => { await onBind(email, authorizationCode); setAuthorizationCode(""); }}>{busy ? "正在验证连接…" : "验证并绑定"}</button></section>;
}

function ApprovalList({ tasks, busy, onDecide }: { tasks: ApprovalTask[]; busy: boolean; onDecide: (task: ApprovalTask, approved: boolean, draft: string, feedback: string) => Promise<void> }) {
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState<Record<string, string>>({});
  if (tasks.length === 0) return <section className="panel empty"><h2>没有待审批任务</h2><p>处理 DRAFT 或 ESCALATE 邮件后，任务会出现在这里。</p></section>;
  return <section className="stack">{tasks.map((task) => {
    const rawOriginal = task.request.payload.body ?? "";
    const displayOriginal = rawOriginal.replace(/\n\n（已应用偏好：.*）\s*$/u, "");
    const draft = drafts[task.thread_id] ?? displayOriginal;
    const isSend = task.request.action === "send_email";
    const evidence = task.request.memory_evidence ?? [];
    const relevantEvidence = evidence.filter((item) => item.evidence_group !== "background_rule");
    const backgroundRules = evidence.filter((item) => item.evidence_group === "background_rule");
    const originalEmail = task.request.original_email;
    return <article className="panel approval-card" key={task.task_id}>
      <div className="section-heading"><div><h2>{isSend ? "发送邮件审批" : "高风险人工处理"}</h2><p>{task.request.payload.subject}</p><small>{task.thread_id}</small></div><Badge tone={task.request.risk_level === "high" ? "danger" : "warning"}>{task.request.risk_level}</Badge></div>
      {originalEmail && <div className="original-email">
        <strong>原始邮件</strong>
        <div className="message-heading"><div><span>FROM</span><strong>{originalEmail.from_name ? originalEmail.from_name + " <" + originalEmail.from + ">" : originalEmail.from}</strong></div></div>
        <h3>{originalEmail.subject}</h3>
        <div className="message-body">{originalEmail.body}</div>
      </div>}
      {task.request.draft_warning && <div className="inline-warning"><strong>草稿已安全回退</strong><span>{task.request.draft_warning}</span></div>}
      <div className="reason-row">{task.request.reason_codes.map((reason) => <Badge key={reason}>{reason}</Badge>)}</div>
      <label>{isSend ? "回复草稿" : "人工回复内容（可选）"}<textarea rows={7} value={draft} onChange={(event) => setDrafts({ ...drafts, [task.thread_id]: event.target.value })} placeholder={isSend ? "检查并修改模型生成的回复" : "系统不会为高风险邮件自动生成草稿。如需回复，请在这里亲自填写完整正文。"} /></label>
      {relevantEvidence.length > 0 && <div className="memory-evidence"><strong>与本次邮件强相关的记忆</strong>{relevantEvidence.map((item) => <div key={item.memory_id}><div><Badge tone="info">{item.memory_type}</Badge><span>{item.content}</span></div><small>匹配：{item.match_reason === "same_contact" ? "同一联系人" : item.match_reason === "related_topic" ? "相关主题" : "通用偏好"} · 来源：{item.source_type} / {item.source_id}{item.score !== undefined ? " · 匹配分 " + item.score.toFixed(2) : ""}</small></div>)}</div>}
      {backgroundRules.length > 0 && <div className="memory-evidence background-rules"><strong>系统背景规则</strong>{backgroundRules.map((item) => <div key={item.memory_id}><div><Badge tone="warning">{item.memory_type}</Badge><span>{item.content}</span></div><small>规则来源：{item.source_type} / {item.source_id}</small></div>)}</div>}
      <label>告诉系统这次应该学到什么（可选）<input value={feedback[task.thread_id] ?? ""} onChange={(event) => setFeedback({ ...feedback, [task.thread_id]: event.target.value })} placeholder="例如：给老师回复时先明确交付日期" /></label>
      <p className="action-hint">{isSend ? "请先检查收件人和正文。点击“批准并发送”后会发送真实邮件。" : "系统不会自动回复高风险邮件。填写正文后可由你明确发送，也可以只标记为已人工处理。"}</p>
      <div className="actions"><button className="secondary danger" disabled={busy} onClick={() => void onDecide(task, false, draft, feedback[task.thread_id] ?? "")}>{isSend ? "拒绝，不发送" : "暂不处理"}</button>{!isSend && <button className="secondary" disabled={busy} onClick={() => void onDecide(task, true, "", feedback[task.thread_id] ?? "")}>不发送，仅标记已处理</button>}<button className="primary" disabled={busy || (!isSend && !draft.trim())} onClick={() => void onDecide(task, true, draft, feedback[task.thread_id] ?? "")}>{isSend ? "批准并发送" : "发送我写的回复"}</button></div>
    </article>;
  })}</section>;
}
function toLocalDateTime(value: string) {
  const date = new Date(value);
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

const calendarDateFormatter = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

function calendarDateKey(value: string | Date) {
  const parts = calendarDateFormatter.formatToParts(new Date(value));
  const part = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((item) => item.type === type)?.value ?? "";
  return `${part("year")}-${part("month")}-${part("day")}`;
}

function eventsOverlap(first: CalendarEvent, second: CalendarEvent) {
  return new Date(first.start_at) < new Date(second.end_at)
    && new Date(first.end_at) > new Date(second.start_at);
}

function eventConflicts(
  event: CalendarEvent,
  events: CalendarEvent[],
  excludedEventId?: string | null,
) {
  return events.filter((item) =>
    item.event_id !== excludedEventId && eventsOverlap(event, item)
  );
}

function calendarTimeRange(event: CalendarEvent) {
  const formatTime = (value: string) => new Date(value).toLocaleTimeString(
    "zh-CN",
    { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Shanghai" },
  );
  const end = calendarDateKey(event.start_at) === calendarDateKey(event.end_at)
    ? formatTime(event.end_at)
    : new Date(event.end_at).toLocaleString(
      "zh-CN",
      { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Shanghai" },
    );
  return `${formatTime(event.start_at)}–${end}`;
}

function CalendarMonthView({ events }: { events: CalendarEvent[] }) {
  const now = new Date();
  const [monthCursor, setMonthCursor] = useState(
    () => new Date(now.getFullYear(), now.getMonth(), 1),
  );
  const [selectedDate, setSelectedDate] = useState(() => calendarDateKey(now));
  const year = monthCursor.getFullYear();
  const month = monthCursor.getMonth();
  const leadingDays = (new Date(year, month, 1).getDay() + 6) % 7;
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const cells: Array<number | null> = [
    ...Array.from({ length: leadingDays }, () => null),
    ...Array.from({ length: daysInMonth }, (_, index) => index + 1),
  ];
  while (cells.length % 7 !== 0) cells.push(null);

  const dayKey = (day: number) =>
    `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
  const eventsByDate = events.reduce<Record<string, CalendarEvent[]>>((grouped, event) => {
    const key = calendarDateKey(event.start_at);
    grouped[key] = [...(grouped[key] ?? []), event];
    return grouped;
  }, {});
  const selectedEvents = eventsByDate[selectedDate] ?? [];
  const today = calendarDateKey(now);

  function moveMonth(offset: number) {
    const next = new Date(year, month + offset, 1);
    setMonthCursor(next);
    setSelectedDate(
      `${next.getFullYear()}-${String(next.getMonth() + 1).padStart(2, "0")}-01`,
    );
  }

  function returnToday() {
    setMonthCursor(new Date(now.getFullYear(), now.getMonth(), 1));
    setSelectedDate(today);
  }

  return <article className="panel calendar-month-panel">
    <div className="calendar-toolbar">
      <div><h2>{year} 年 {month + 1} 月</h2><p>点击任意日期，查看当天的具体安排。</p></div>
      <div className="calendar-navigation">
        <button className="secondary" onClick={() => moveMonth(-1)}>上个月</button>
        <button className="secondary" onClick={returnToday}>今天</button>
        <button className="secondary" onClick={() => moveMonth(1)}>下个月</button>
      </div>
    </div>
    <div className="calendar-weekdays" aria-hidden="true">
      {["一", "二", "三", "四", "五", "六", "日"].map((weekday) => <span key={weekday}>周{weekday}</span>)}
    </div>
    <div className="calendar-month-grid">
      {cells.map((day, index) => {
        if (day === null) return <div className="calendar-day calendar-day-empty" key={`empty-${index}`} />;
        const key = dayKey(day);
        const dayEvents = eventsByDate[key] ?? [];
        const hasConflict = dayEvents.some((event) =>
          eventConflicts(event, events, event.event_id).length > 0
        );
        return <button
          className={`calendar-day ${key === selectedDate ? "calendar-day-selected" : ""} ${key === today ? "calendar-day-today" : ""} ${hasConflict ? "calendar-day-conflict" : ""}`}
          key={key}
          onClick={() => setSelectedDate(key)}
          aria-label={`${key}，${dayEvents.length} 项日程`}
        >
          <span className="calendar-day-number">{day}</span>
          <span className="calendar-day-markers">
            {dayEvents.slice(0, 2).map((event) => <span className="calendar-day-event-label" key={event.event_id ?? `${event.title}-${event.start_at}`}>{event.title}</span>)}
            {dayEvents.length > 2 && <span className="calendar-day-more">还有 {dayEvents.length - 2} 项</span>}
          </span>
        </button>;
      })}
    </div>
    <div className="calendar-selected-day">
      <div className="section-heading"><div><h3>{selectedDate} 的安排</h3><p>{selectedEvents.length > 0 ? `共 ${selectedEvents.length} 项` : "当天没有安排"}</p></div></div>
      {selectedEvents.length > 0 && <div className="calendar-selected-events">
        {selectedEvents.map((event) => {
          const conflicts = eventConflicts(event, events, event.event_id);
          return <div className={conflicts.length > 0 ? "calendar-selected-event-conflict" : ""} key={event.event_id ?? event.start_at}>
            <span className="calendar-event-time">{calendarTimeRange(event)}</span>
            <div><strong>{event.title}{conflicts.length > 0 && <Badge tone="danger">时间冲突</Badge>}</strong><p>{event.description || "暂无备注"}</p>{conflicts.length > 0 && <small>与“{conflicts.map((item) => item.title).join("、")}”时间重叠</small>}</div>
          </div>;
        })}
      </div>}
    </div>
  </article>;
}

function CalendarPanel({
  approvals,
  events,
  busy,
  onPropose,
  onDecide,
}: {
  approvals: CalendarApproval[];
  events: CalendarEvent[];
  busy: boolean;
  onPropose: (action: "create" | "update" | "delete", event?: CalendarEvent, eventId?: string) => Promise<void>;
  onDecide: (taskId: string, decision: "approve" | "reject", event?: CalendarEvent) => Promise<void>;
}) {
  const initialStart = new Date(Date.now() + 3600000);
  initialStart.setMinutes(0, 0, 0);
  const [title, setTitle] = useState("");
  const [startAt, setStartAt] = useState(toLocalDateTime(initialStart.toISOString()));
  const [endAt, setEndAt] = useState(toLocalDateTime(new Date(initialStart.getTime() + 3600000).toISOString()));
  const [description, setDescription] = useState("");
  const [edits, setEdits] = useState<Record<string, CalendarEvent>>({});
  const [eventEdits, setEventEdits] = useState<Record<string, CalendarEvent>>({});
  const [editingEventId, setEditingEventId] = useState("");
  const actionNames = { create: "创建日程", update: "修改日程", delete: "删除日程" };

  function editedEvent(task: CalendarApproval) {
    return edits[task.task_id] ?? task.event;
  }

  const approvalHasConflict = approvals.some((task) =>
    task.action !== "delete"
    && eventConflicts(editedEvent(task), events, task.event_id).length > 0
  );

  return <section className="stack">
    <CalendarMonthView events={events} />
    {approvalHasConflict && <div className="alert calendar-conflict-warning">待审批日程与现有安排时间重叠。请先修改开始或结束时间；后端也会阻止冲突日程写入。</div>}
    {approvals.length > 0 && <article className="panel"><div className="section-heading"><div><h2>待审批的日程操作</h2><p>邮件建议和手动操作都不会直接写入日历，请逐条确认。</p></div><Badge tone="warning">{approvals.length} 项</Badge></div><div className="calendar-approval-list">{approvals.map((task) => { const event = editedEvent(task); const editable = task.action !== "delete"; return <div className="calendar-approval" key={task.task_id}><div className="calendar-approval-title"><Badge tone="warning">{actionNames[task.action]}</Badge>{task.source_thread_id && <span>来自邮件处理</span>}</div>{editable ? <><label>标题<input value={event.title} onChange={(change) => setEdits({ ...edits, [task.task_id]: { ...event, title: change.target.value } })} /></label><div className="calendar-time-grid"><label>开始时间<input type="datetime-local" value={toLocalDateTime(event.start_at)} onChange={(change) => setEdits({ ...edits, [task.task_id]: { ...event, start_at: new Date(change.target.value).toISOString() } })} /></label><label>结束时间<input type="datetime-local" value={toLocalDateTime(event.end_at)} onChange={(change) => setEdits({ ...edits, [task.task_id]: { ...event, end_at: new Date(change.target.value).toISOString() } })} /></label></div></> : <div className="calendar-delete-preview"><strong>{event.title}</strong><span>{new Date(event.start_at).toLocaleString("zh-CN", { hour12: false })}</span></div>}<div className="actions"><button className="secondary danger" disabled={busy} onClick={() => void onDecide(task.task_id, "reject")}>拒绝</button><button className="primary" disabled={busy || !event.title.trim()} onClick={() => void onDecide(task.task_id, "approve", editable ? event : undefined)}>批准{actionNames[task.action]}</button></div></div>; })}</div></article>}
    <article className="panel"><div className="section-heading"><div><h2>新建日程申请</h2><p>提交后先进入上方审批区，批准后才会真正创建。</p></div><Badge tone="info">MockCalendar</Badge></div><label>日程标题<input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="例如：项目周会" /></label><div className="calendar-time-grid"><label>开始时间<input type="datetime-local" value={startAt} onChange={(event) => setStartAt(event.target.value)} /></label><label>结束时间<input type="datetime-local" value={endAt} onChange={(event) => setEndAt(event.target.value)} /></label></div><label>备注（可选）<textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} /></label><div className="actions"><button className="primary" disabled={busy || !title.trim() || !startAt || !endAt} onClick={async () => { await onPropose("create", { title: title.trim(), start_at: new Date(startAt).toISOString(), end_at: new Date(endAt).toISOString(), timezone: "Asia/Shanghai", attendees: [], description }); setTitle(""); setDescription(""); }}>提交创建申请</button></div></article>
    <article className="panel"><div className="section-heading"><div><h2>已批准的日程</h2><p>当前由本地 MockCalendar 执行，后续可替换为飞书日历。</p></div><Badge tone="success">{events.length} 项</Badge></div>{events.length === 0 ? <div className="empty compact-empty">还没有已创建的日程</div> : <div className="calendar-event-grid">{events.map((event) => { const eventId = event.event_id ?? ""; const editing = editingEventId === eventId; const draft = eventEdits[eventId] ?? event; return <div className={`calendar-event ${editing ? "calendar-event-editing" : ""}`} key={eventId}>{editing ? <div className="calendar-event-editor"><label>标题<input value={draft.title} onChange={(change) => setEventEdits({ ...eventEdits, [eventId]: { ...draft, title: change.target.value } })} /></label><label>开始<input type="datetime-local" value={toLocalDateTime(draft.start_at)} onChange={(change) => { if (change.target.value) setEventEdits({ ...eventEdits, [eventId]: { ...draft, start_at: new Date(change.target.value).toISOString() } }); }} /></label><label>结束<input type="datetime-local" value={toLocalDateTime(draft.end_at)} onChange={(change) => { if (change.target.value) setEventEdits({ ...eventEdits, [eventId]: { ...draft, end_at: new Date(change.target.value).toISOString() } }); }} /></label></div> : <div><strong>{event.title}</strong><span>{new Date(event.start_at).toLocaleString("zh-CN", { hour12: false })}</span><span>至 {new Date(event.end_at).toLocaleString("zh-CN", { hour12: false })}</span></div>}<div className="calendar-event-actions">{editing ? <><button className="secondary" disabled={busy} onClick={() => setEditingEventId("")}>取消</button><button className="primary" disabled={busy || !draft.title.trim()} onClick={async () => { await onPropose("update", draft, eventId); setEditingEventId(""); }}>提交修改申请</button></> : <><button className="secondary" disabled={busy} onClick={() => { setEventEdits({ ...eventEdits, [eventId]: event }); setEditingEventId(eventId); }}>修改</button><button className="secondary danger" disabled={busy} onClick={() => void onPropose("delete", undefined, eventId)}>申请删除</button></>}</div></div>; })}</div>}</article>
  </section>;
}

function MemoryPanel({
  memories,
  busy,
  onCreate,
  onUpdate,
  onDelete,
}: {
  memories: MemoryRecord[];
  busy: boolean;
  onCreate: (type: "semantic" | "procedural", content: string, scope: "account" | "global") => Promise<void>;
  onUpdate: (id: string, change: { content?: string; status?: "active" | "candidate" | "inactive" | "archived" }) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}) {
  const [type, setType] = useState<"semantic" | "procedural">("semantic");
  const [scope, setScope] = useState<"account" | "global">("account");
  const [content, setContent] = useState("");
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [editingId, setEditingId] = useState("");
  const typeNames: Record<string, string> = {
    session: "运行审计",
    semantic: "回复偏好",
    episodic: "历史案例",
    procedural: "处理规则",
  };
  const statusNames: Record<string, string> = {
    active: "正在使用",
    candidate: "待观察",
    inactive: "已停用",
    archived: "已归档",
  };
  const sourceNames: Record<string, string> = {
    user_explicit: "你主动添加",
    approval_feedback: "审批反馈中学习",
    approval: "历史审批",
    agent_run: "当前处理任务",
    system_policy: "系统安全规则",
    fixture: "演示数据",
  };

  return <section className="stack">
    <article className="panel memory-create">
      <div className="section-heading"><div><h2>添加一条长期记忆</h2><p>直接用自然语言告诉系统以后应该怎么回复或处理邮件。</p></div><Badge tone="info">{memories.length} 条记忆</Badge></div>
      <div className="memory-examples">
        <div><strong>回复偏好</strong><span>例如：“回复老师时简短正式，并明确交付日期。”</span></div>
        <div><strong>处理规则</strong><span>例如：“涉及付款账号变更时必须让我人工确认。”</span></div>
      </div>
      <div className="memory-form">
        <label>你想让系统记住什么？<select value={type} onChange={(event) => setType(event.target.value as "semantic" | "procedural")}><option value="semantic">我的回复偏好</option><option value="procedural">必须遵守的处理规则</option></select><small>{type === "semantic" ? "用于调整草稿的语气、格式和表达习惯。" : "用于约束系统遇到特定情况时应该怎么处理。"}</small></label>
        <label>在哪些邮箱中使用？<select value={scope} onChange={(event) => setScope(event.target.value as "account" | "global")}><option value="account">只用于当前 QQ 邮箱</option><option value="global">以后连接的所有邮箱</option></select><small>{scope === "account" ? "不会影响你以后连接的其他邮箱。" : "这条规则会跨邮箱复用，请谨慎选择。"}</small></label>
      </div>
      <label>记忆内容<textarea rows={3} value={content} onChange={(event) => setContent(event.target.value)} placeholder={type === "semantic" ? "例如：回复朋友时自然一点，不要使用太正式的称呼。" : "例如：涉及合同、付款或账号变更时必须人工确认。"} /></label>
      <div className="actions"><button className="primary" disabled={busy || !content.trim()} onClick={async () => { await onCreate(type, content.trim(), scope); setContent(""); }}>保存这条记忆</button></div>
    </article>
    <div className="memory-list-heading"><div><h2>系统现在记住的内容</h2><p>“待观察”不会参与草稿或风险判断；点击“确认并启用”后才会成为正式偏好。“运行审计”只记录流程状态，永不参与召回。</p></div></div>
    {memories.map((memory) => {
      const draft = edits[memory.memory_id] ?? memory.content;
      const active = memory.status === "active";
      const editing = editingId === memory.memory_id;
      return <article className="panel memory-card" key={memory.memory_id}>
        <div className="section-heading"><div className="reason-row"><Badge tone="info">{typeNames[memory.memory_type] ?? memory.memory_type}</Badge><Badge tone={memory.status === "candidate" ? "warning" : active ? "success" : "neutral"}>{statusNames[memory.status] ?? memory.status}</Badge><Badge>{memory.account_id === null ? "所有邮箱" : "当前邮箱"}</Badge></div><small>{sourceNames[memory.source_type] ?? memory.source_type}</small></div>
        {editing ? <label>修改记忆内容<textarea rows={3} value={draft} onChange={(event) => setEdits({ ...edits, [memory.memory_id]: event.target.value })} /></label> : <p className="memory-content">{memory.content}</p>}
        {memory.status === "candidate" && <p className="action-hint">这条候选偏好尚未参与任何草稿或风险判断。</p>}
        <details className="memory-technical"><summary>查看这条记忆的详细信息</summary><div className="memory-meta"><span>置信度：{Math.round(memory.confidence * 100)}%</span><span>重要度：{Math.round(memory.importance * 100)}%</span><span>证据次数：{memory.evidence_count}</span><span>版本：{memory.version}</span></div></details>
        <div className="actions">{editing ? <><button className="secondary" disabled={busy} onClick={() => { setEditingId(""); setEdits({ ...edits, [memory.memory_id]: memory.content }); }}>取消</button><button className="primary" disabled={busy || !draft.trim() || draft === memory.content} onClick={async () => { await onUpdate(memory.memory_id, { content: draft.trim() }); setEditingId(""); }}>保存修改</button></> : <><button className="secondary danger" disabled={busy} onClick={() => { if (window.confirm("确定删除这条记忆吗？删除后它不会再参与草稿生成。")) void onDelete(memory.memory_id); }}>删除</button><button className="secondary" disabled={busy} onClick={() => void onUpdate(memory.memory_id, { status: active ? "inactive" : "active" })}>{active ? "停用这条记忆" : memory.status === "candidate" ? "确认并启用" : "重新启用"}</button><button className="secondary" disabled={busy} onClick={() => { setEdits({ ...edits, [memory.memory_id]: memory.content }); setEditingId(memory.memory_id); }}>修改内容</button></>}</div>
      </article>;
    })}
  </section>;
}
