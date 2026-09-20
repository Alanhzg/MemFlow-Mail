import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import type {
  AgentRun,
  ApprovalTask,
  MailMessage,
  MemoryRecord,
  Page,
} from "./types";

const navigation: Array<{ id: Page; label: string; hint: string }> = [
  { id: "inbox", label: "模拟收件箱", hint: "选择邮件" },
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
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [approvals, setApprovals] = useState<ApprovalTask[]>([]);
  const [memories, setMemories] = useState<MemoryRecord[]>([]);
  const [selectedEmailId, setSelectedEmailId] = useState("");
  const [selectedRunId, setSelectedRunId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [nextMessages, nextRuns, nextApprovals, nextMemories] = await Promise.all([
        api.messages(),
        api.runs(),
        api.approvals(),
        api.memories(),
      ]);
      setMessages(nextMessages);
      setRuns(nextRuns);
      setApprovals(nextApprovals);
      setMemories(nextMemories);
      setSelectedEmailId((current) => current || nextMessages[0]?.message_id || "");
      setSelectedRunId((current) => current || nextRuns[0]?.thread_id || "");
      setError("");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "无法连接 FastAPI");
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

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">M</div>
          <div><strong>MemFlow Mail</strong><span>Stage 1 · Local MVP</span></div>
        </div>
        <nav>
          {navigation.map((item) => (
            <button key={item.id} className={page === item.id ? "nav-active" : ""} onClick={() => setPage(item.id)}>
              <span>{item.label}</span><small>{item.hint}</small>
              {item.id === "approvals" && approvals.length > 0 && <b>{approvals.length}</b>}
            </button>
          ))}
        </nav>
        <div className="connection"><i />FastAPI · Mock 模式</div>
      </aside>

      <main>
        <header className="topbar">
          <div><p>PERSONAL EMAIL AGENT</p><h1>{navigation.find((item) => item.id === page)?.label}</h1></div>
          <button className="secondary" onClick={() => void refresh()}>刷新数据</button>
        </header>
        {error && <div className="alert">{error}<button onClick={() => setError("")}>×</button></div>}

        {page === "inbox" && (
          <section className="stack">
            <div className="intro"><h2>合成邮件队列</h2><p>当前数据全部来自 Mock Mail Provider，不会连接或发送真实邮件。</p></div>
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
            <label>选择模拟邮件<select value={selectedEmailId} onChange={(event) => setSelectedEmailId(event.target.value)}>{messages.map((message) => <option key={message.message_id} value={message.message_id}>{message.subject}</option>)}</select></label>
            {selectedMessage && <><div className="message-heading"><div><span>FROM</span><strong>{selectedMessage.from_name ?? selectedMessage.from}</strong></div><Badge tone="info">未连接真实邮箱</Badge></div><h2>{selectedMessage.subject}</h2><div className="message-body">{selectedMessage.body}</div><button className="primary wide" disabled={busy} onClick={() => void startRun()}>{busy ? "处理中…" : "启动 LangGraph 处理"}</button></>}
          </section>
        )}

        {page === "approvals" && <ApprovalList tasks={approvals} busy={busy} onDecide={decide} />}

        {page === "memories" && (
          <section className="panel"><div className="section-heading"><div><h2>用户记忆</h2><p>候选记忆来自用户修改或反馈，不会自动提升为稳定偏好。</p></div><Badge tone="info">{memories.length} 条</Badge></div>
            <div className="table-wrap"><table><thead><tr><th>类型</th><th>内容</th><th>来源</th><th>置信度</th><th>状态</th></tr></thead><tbody>{memories.map((memory) => <tr key={memory.memory_id}><td>{memory.memory_type}</td><td>{memory.content}</td><td>{memory.source_type}</td><td>{memory.confidence.toFixed(2)}</td><td><Badge tone={memory.status === "candidate" ? "warning" : "success"}>{memory.status}</Badge></td></tr>)}</tbody></table></div>
          </section>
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

function ApprovalList({ tasks, busy, onDecide }: { tasks: ApprovalTask[]; busy: boolean; onDecide: (task: ApprovalTask, approved: boolean, draft: string, feedback: string) => Promise<void> }) {
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState<Record<string, string>>({});
  if (tasks.length === 0) return <section className="panel empty"><h2>没有待审批任务</h2><p>处理 DRAFT 或 ESCALATE 邮件后，任务会出现在这里。</p></section>;
  return <section className="stack">{tasks.map((task) => { const original = task.request.payload.body ?? ""; const draft = drafts[task.thread_id] ?? original; return <article className="panel approval-card" key={task.task_id}><div className="section-heading"><div><h2>{task.request.action === "send_email" ? "发送邮件审批" : "高风险人工处理"}</h2><p>{task.thread_id}</p></div><Badge tone={task.request.risk_level === "high" ? "danger" : "warning"}>{task.request.risk_level}</Badge></div><div className="reason-row">{task.request.reason_codes.map((reason) => <Badge key={reason}>{reason}</Badge>)}</div><label>回复草稿<textarea rows={7} disabled={task.request.action !== "send_email"} value={draft} onChange={(event) => setDrafts({ ...drafts, [task.thread_id]: event.target.value })} /></label><label>反馈（可选）<input value={feedback[task.thread_id] ?? ""} onChange={(event) => setFeedback({ ...feedback, [task.thread_id]: event.target.value })} placeholder="说明批准、修改或拒绝的原因" /></label><div className="actions"><button className="secondary danger" disabled={busy} onClick={() => void onDecide(task, false, draft, feedback[task.thread_id] ?? "")}>拒绝</button><button className="primary" disabled={busy} onClick={() => void onDecide(task, true, draft, feedback[task.thread_id] ?? "")}>批准</button></div></article>; })}</section>;
}

