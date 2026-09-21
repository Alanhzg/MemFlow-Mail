import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import type {
  AgentRun,
  ApprovalTask,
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
  { id: "memories", label: "记忆", hint: "查看偏好" },
  { id: "trace", label: "执行轨迹", hint: "检查状态" },
];

function Badge({ children, tone = "neutral" }: { children: React.ReactNode; tone?: string }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export default function App() {
  const [page, setPage] = useState<Page>("inbox");
  const [messages, setMessages] = useState<MailMessage[]>([]);
  const [account, setAccount] = useState<MailAccountStatus>({ connected: false, provider: "mock" });
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [approvals, setApprovals] = useState<ApprovalTask[]>([]);
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [selectedEmailId, setSelectedEmailId] = useState("");
  const [selectedRunId, setSelectedRunId] = useState("");
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async (showFeedback = false) => {
    if (showFeedback) {
      setRefreshing(true);
      setNotice("");
    }
    try {
      const [nextAccount, nextMessages, nextRuns, nextApprovals, nextMemories] = await Promise.all([
        api.account(),
        api.messages(),
        api.runs(),
        api.approvals(),
        api.memories(),
      ]);
      setAccount(nextAccount);
      setMessages(nextMessages);
      setRuns(nextRuns);
      setApprovals(nextApprovals);
      setMemories(nextMemories);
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

  async function startRun() {
    if (!selectedEmailId) return;
    setBusy(true);
    try {
      const run = await api.startRun(selectedEmailId);
      setSelectedRunId(run.thread_id);
      await refresh();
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

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">M</div>
          <div><strong>MemFlow Mail</strong><span>Stage 3 · Hierarchical Memory</span></div>
        </div>
        <nav>
          {navigation.map((item) => (
            <button key={item.id} className={page === item.id ? "nav-active" : ""} onClick={() => setPage(item.id)}>
              <span>{item.label}</span><small>{item.hint}</small>
              {item.id === "approvals" && approvals.length > 0 && <b>{approvals.length}</b>}
            </button>
          ))}
        </nav>
        <div className="connection"><i />{account.connected ? "QQ 已连接" : "Mock 邮箱"} · {account.model === "deepseek" ? "DeepSeek" : "MockModel"}</div>
      </aside>

      <main>
        <header className="topbar">
          <div><p>PERSONAL EMAIL AGENT</p><h1>{navigation.find((item) => item.id === page)?.label}</h1></div>
          <button className="secondary" disabled={refreshing} aria-busy={refreshing} onClick={() => void refresh(true)}>{refreshing ? "正在刷新…" : "刷新数据"}</button>
        </header>
        {error && <div className="alert">{error}<button onClick={() => setError("")}>×</button></div>}
        {notice && <div className="notice" role="status">{notice}<button onClick={() => setNotice("")}>×</button></div>}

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
            {selectedMessage && <><div className="message-heading"><div><span>FROM</span><strong>{selectedMessage.from_name ?? selectedMessage.from}</strong></div><Badge tone="info">{account.connected ? "QQ 邮箱" : "Mock 邮件"}</Badge></div><h2>{selectedMessage.subject}</h2><div className="message-body">{selectedMessage.body}</div>{(selectedMessage.attachments?.length ?? 0) > 0 && <div className="reason-row">{selectedMessage.attachments?.map((item) => <Badge key={item.filename}>附件：{item.filename} · {item.size} B</Badge>)}</div>}<button className="primary wide" disabled={busy} onClick={() => void startRun()}>{busy ? "处理中…" : "启动 LangGraph 处理"}</button></>}
          </section>
        )}

        {page === "approvals" && <ApprovalList tasks={approvals} busy={busy} onDecide={decide} />}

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
  return <section className="stack">{tasks.map((task) => { const rawOriginal = task.request.payload.body ?? ""; const displayOriginal = rawOriginal.replace(/\n\n（已应用偏好：.*）\s*$/u, ""); const draft = drafts[task.thread_id] ?? displayOriginal; const isSend = task.request.action === "send_email"; const evidence = task.request.memory_evidence ?? []; return <article className="panel approval-card" key={task.task_id}><div className="section-heading"><div><h2>{isSend ? "发送邮件审批" : "高风险人工处理"}</h2><p>{task.request.payload.subject}</p><small>{task.thread_id}</small></div><Badge tone={task.request.risk_level === "high" ? "danger" : "warning"}>{task.request.risk_level}</Badge></div><div className="reason-row">{task.request.reason_codes.map((reason) => <Badge key={reason}>{reason}</Badge>)}</div>{isSend && <label>回复草稿<textarea rows={7} value={draft} onChange={(event) => setDrafts({ ...drafts, [task.thread_id]: event.target.value })} /></label>}{evidence.length > 0 && <div className="memory-evidence"><strong>本次草稿使用的记忆</strong>{evidence.map((item) => <div key={item.memory_id}><div><Badge tone="info">{item.memory_type}</Badge><span>{item.content}</span></div><small>来源：{item.source_type} / {item.source_id}{item.score !== undefined ? ` · 匹配分 ${item.score.toFixed(2)}` : ""}</small></div>)}</div>}<label>反馈（可选）<input value={feedback[task.thread_id] ?? ""} onChange={(event) => setFeedback({ ...feedback, [task.thread_id]: event.target.value })} placeholder="说明批准、修改或拒绝的原因" /></label><div className="actions"><button className="secondary danger" disabled={busy} onClick={() => void onDecide(task, false, draft, feedback[task.thread_id] ?? "")}>{isSend ? "拒绝发送" : "暂不处理"}</button><button className="primary" disabled={busy} onClick={() => void onDecide(task, true, draft, feedback[task.thread_id] ?? "")}>{isSend ? "批准发送" : "确认已处理"}</button></div></article>; })}</section>;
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
  const typeNames: Record<string, string> = {
    session: "会话记忆",
    semantic: "语义记忆",
    episodic: "情景记忆",
    procedural: "程序记忆",
  };

  return <section className="stack">
    <article className="panel memory-create">
      <div className="section-heading"><div><h2>四层记忆系统</h2><p>会话记忆记录当前任务；语义记忆保存偏好；情景记忆保存历史案例；程序记忆保存稳定规则。</p></div><Badge tone="info">{memories.length} 条</Badge></div>
      <div className="memory-form">
        <label>记忆类型<select value={type} onChange={(event) => setType(event.target.value as "semantic" | "procedural")}><option value="semantic">语义记忆（偏好/事实）</option><option value="procedural">程序记忆（规则/流程）</option></select></label>
        <label>适用范围<select value={scope} onChange={(event) => setScope(event.target.value as "account" | "global")}><option value="account">当前邮箱</option><option value="global">全部邮箱</option></select></label>
      </div>
      <label>明确告诉系统要记住什么<textarea rows={3} value={content} onChange={(event) => setContent(event.target.value)} placeholder="例如：回复老师时保持简洁、正式。" /></label>
      <div className="actions"><button className="primary" disabled={busy || !content.trim()} onClick={async () => { await onCreate(type, content.trim(), scope); setContent(""); }}>新增记忆</button></div>
    </article>
    {memories.map((memory) => {
      const draft = edits[memory.memory_id] ?? memory.content;
      const active = memory.status === "active";
      return <article className="panel memory-card" key={memory.memory_id}>
        <div className="section-heading"><div className="reason-row"><Badge tone="info">{typeNames[memory.memory_type] ?? memory.memory_type}</Badge><Badge tone={memory.status === "candidate" ? "warning" : active ? "success" : "neutral"}>{memory.status}</Badge>{memory.account_id === null && <Badge>全局</Badge>}</div><small>v{memory.version} · 证据 {memory.evidence_count}</small></div>
        <textarea rows={3} value={draft} onChange={(event) => setEdits({ ...edits, [memory.memory_id]: event.target.value })} />
        <div className="memory-meta"><span>来源：{memory.source_type}</span><span>置信度：{memory.confidence.toFixed(2)}</span><span>重要度：{memory.importance.toFixed(2)}</span></div>
        <div className="actions"><button className="secondary danger" disabled={busy} onClick={() => void onDelete(memory.memory_id)}>删除</button><button className="secondary" disabled={busy} onClick={() => void onUpdate(memory.memory_id, { status: active ? "inactive" : "active" })}>{active ? "停用" : "启用"}</button><button className="primary" disabled={busy || !draft.trim() || draft === memory.content} onClick={() => void onUpdate(memory.memory_id, { content: draft.trim() })}>保存修改</button></div>
      </article>;
    })}
  </section>;
}
