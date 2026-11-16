import type { AgentRunSummary, MailMessage } from "../types";
import Badge from "../components/Badge";

export default function MailDetailPanel({
  connected,
  messages,
  selectedEmailId,
  selectedMessage,
  selectedEmailRun,
  busy,
  onSelect,
  onStart,
}: {
  connected: boolean;
  messages: MailMessage[];
  selectedEmailId: string;
  selectedMessage?: MailMessage;
  selectedEmailRun?: AgentRunSummary;
  busy: boolean;
  onSelect: (messageId: string) => void;
  onStart: () => Promise<void>;
}) {
  const actionLabel = selectedEmailRun?.status === "pending_approval"
    ? "查看待审批流程"
    : selectedEmailRun?.status === "completed"
      ? "明确重新处理此邮件"
      : "开始分析并生成草稿";
  return <section className="panel detail-panel">
    <label>选择邮件<select value={selectedEmailId} onChange={(event) => onSelect(event.target.value)}>{messages.map((message) => <option key={message.message_id} value={message.message_id}>{message.subject}</option>)}</select></label>
    {selectedMessage && <>
      <div className="message-heading"><div><span>FROM</span><strong>{selectedMessage.from_name ?? selectedMessage.from}</strong></div><Badge tone="info">{connected ? "QQ 邮箱" : "Mock 邮件"}</Badge></div>
      <h2>{selectedMessage.subject}</h2>
      <div className="message-body">{selectedMessage.body}</div>
      {(selectedMessage.attachments?.length ?? 0) > 0 && <div className="reason-row">{selectedMessage.attachments?.map((item) => <Badge key={item.filename}>附件：{item.filename} · {item.size} B</Badge>)}</div>}
      <p className="action-hint">下一步会分析邮件并生成草稿，但不会直接发送。</p>
      <button data-testid="start-run" className="primary wide" disabled={busy} onClick={() => void onStart()}>{busy ? "正在分析并生成草稿…" : actionLabel}</button>
    </>}
  </section>;
}
