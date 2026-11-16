import { useEffect, useState } from "react";
import type { AgentRun, AgentRunSummary, MailMessage } from "../types";
import Badge from "../components/Badge";
import Icon from "../components/Icon";
import { priorityLabel } from "../labels";

function messageStatus(run?: AgentRunSummary) {
  if (!run) return { label: "未处理", tone: undefined as "warning" | "danger" | "success" | "info" | undefined };
  if (run.status === "pending_approval") return { label: "待审批", tone: "warning" as const };
  if (run.risk_level === "high") return { label: "高风险", tone: "danger" as const };
  if (run.status === "completed") return { label: "已完成", tone: "success" as const };
  return { label: "处理中", tone: "info" as const };
}

function senderInitial(message: MailMessage) {
  return (message.from_name || message.from || "邮").trim().slice(0, 1).toUpperCase();
}

function formatReceived(value?: string | null) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleString("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
}

export default function InboxPanel({
  connected, messages, total, hasMore, appliedQuery, loading,
  selectedEmailId = "", selectedMessage, selectedEmailRun, runs = [], approvalsCount = 0,
  busy = false, onSearch, onLoadMore, onSelect, onOpenDetail, onStart,
}: {
  connected: boolean;
  messages: MailMessage[];
  total: number;
  hasMore: boolean;
  appliedQuery: string;
  loading: boolean;
  selectedEmailId?: string;
  selectedMessage?: MailMessage;
  selectedEmailRun?: AgentRun;
  runs?: AgentRunSummary[];
  approvalsCount?: number;
  busy?: boolean;
  onSearch: (query: string) => void;
  onLoadMore: () => Promise<void>;
  onSelect: (messageId: string) => void;
  onOpenDetail?: () => void;
  onStart?: () => Promise<void>;
}) {
  const [query, setQuery] = useState(appliedQuery);
  useEffect(() => setQuery(appliedQuery), [appliedQuery]);

  const currentMessage = selectedMessage ?? messages.find((message) => message.message_id === selectedEmailId) ?? messages[0];
  // 列表明细分离：摘要里有状态，完整状态按需拉取。
  const currentSummary = runs.find((run) => run.email_id === currentMessage?.message_id);
  const currentRun = selectedEmailRun;
  const currentStatus = currentRun?.status ?? currentSummary?.status;
  const highRiskCount = runs.filter((run) => run.risk_level === "high").length;
  const dueCount = runs.reduce((count, run) => count + (run.due_task_count ?? 0), 0);
  const tasks = currentRun?.state.detected_tasks ?? [];
  const priority = currentRun?.state.priority;
  const priorityReasons = currentRun?.state.priority_reasons ?? [];
  const actionLabel = currentStatus === "pending_approval"
    ? "查看待审批流程"
    : currentStatus === "completed" ? "重新处理" : "开始处理";

  return <section className="inbox-page">
    <div className="inbox-commandbar">
      <form className="inbox-search" onSubmit={(event) => { event.preventDefault(); onSearch(query.trim()); }}>
        <Icon name="search" />
        <label className="sr-only" htmlFor="inbox-query">搜索邮件</label>
        <input id="inbox-query" data-testid="inbox-search" type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="输入主题、发件人或邮箱地址" />
        {appliedQuery && <button className="text-button" disabled={loading} type="button" onClick={() => { setQuery(""); onSearch(""); }}>清除</button>}
      </form>
      <span className="inbox-source">{connected ? "QQ 未读邮件" : "Mock 演示邮箱"}</span>
    </div>

    <div className="inbox-summary" aria-label="收件箱摘要">
      <div><Icon name="inbox" /><span><strong>{total}</strong> 封邮件<small>当前邮箱</small></span></div>
      <div><Icon name="approval" /><span><strong>{approvalsCount}</strong> 待审批<small>需要你的处理</small></span></div>
      <div className={highRiskCount ? "summary-danger" : ""}><Icon name="risk" /><span><strong>{highRiskCount}</strong> 高风险<small>建议优先核对</small></span></div>
      <div><Icon name="clock" /><span><strong>{dueCount}</strong> 个近期截止<small>来自明确待办</small></span></div>
    </div>

    {messages.length === 0 ? <div className="panel empty"><h3>没有找到邮件</h3><p>{appliedQuery ? "请尝试其他主题或发件人关键词。" : "同步后，新邮件会显示在这里。"}</p></div> : <div className="inbox-workspace">
      <div className="mail-list-pane">
        <div className="mail-list-toolbar"><strong>全部邮件</strong><span>已显示 {messages.length} / {total} 封</span></div>
        <div className="mail-list">
          {messages.map((message) => {
            const run = runs.find((item) => item.email_id === message.message_id);
            const status = messageStatus(run);
            const selected = message.message_id === currentMessage?.message_id;
            return <button className={`mail-row ${selected ? "mail-row-selected" : ""}`} data-message-id={message.message_id} key={message.message_id} onClick={() => onSelect(message.message_id)}>
              <span className="sender-avatar">{senderInitial(message)}</span>
              <span className="mail-row-copy"><span className="mail-row-head"><strong>{message.from_name || message.from}</strong><time>{formatReceived(message.received_at)}</time></span><b>{message.subject}</b><small>{message.body}</small></span>
              <Badge tone={status.tone}>{status.label}</Badge>
            </button>;
          })}
        </div>
        {hasMore && <button className="secondary load-more" disabled={loading} onClick={() => void onLoadMore()}>{loading ? "正在加载…" : `加载更多（剩余 ${total - messages.length} 封）`}</button>}
      </div>

      {currentMessage && <article className="mail-preview-pane">
        <header className="preview-sender"><span className="sender-avatar large">{senderInitial(currentMessage)}</span><div><strong>{currentMessage.from_name || currentMessage.from}</strong><small>{currentMessage.from}</small></div><time>{formatReceived(currentMessage.received_at)}</time></header>
        <h2>{currentMessage.subject}</h2>
        <div className="preview-body">{currentMessage.body}</div>
        {tasks.length > 0 && <section className="preview-tasks"><h3><Icon name="tasks" />AI 提取的待办任务</h3>{tasks.map((task) => <div key={task.task_id}><span><i />{task.title}</span>{task.due_text && <time><Icon name="calendar" />{task.due_text}</time>}</div>)}</section>}
        {priority && <section className={`preview-priority priority-${priority}`}><h3><Icon name="sparkle" />优先级判断</h3><p><strong>{priorityLabel(priority)}：</strong>{priorityReasons.map((reason) => reason.label).join("；") || "根据邮件类型与风险综合判断"}</p></section>}
        {!currentSummary && !currentRun && <section className="preview-ready"><Icon name="sparkle" /><div><strong>准备交给邮件智能体</strong><p>系统会提取待办、检索记忆并制定处理计划，不会直接发送邮件。</p></div></section>}
        <footer className="preview-actions"><button className="primary icon-button-with-label" data-testid="start-run" disabled={busy || !onStart} onClick={() => void onStart?.()}><Icon name="arrow" />{busy ? "正在处理…" : actionLabel}</button><button className="secondary" onClick={onOpenDetail}>打开完整邮件</button></footer>
      </article>}
    </div>}
  </section>;
}
