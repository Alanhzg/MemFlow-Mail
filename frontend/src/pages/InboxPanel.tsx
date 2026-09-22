import type { MailMessage } from "../types";
import Badge from "../components/Badge";

export default function InboxPanel({
  connected,
  messages,
  onSelect,
}: {
  connected: boolean;
  messages: MailMessage[];
  onSelect: (messageId: string) => void;
}) {
  return <section className="stack">
    <div className="intro"><h2>{connected ? "QQ 未读邮件" : "合成邮件队列"}</h2><p>{connected ? "点击“同步邮件”后，新的未读邮件会安全保存到本地并自动去重。" : "尚未绑定 QQ 邮箱，当前显示 Mock Mail Provider 的合成数据。"}</p></div>
    <div className="card-grid">
      {messages.map((message) => <article className="mail-card" key={message.message_id}>
        <div className="mail-meta"><Badge>{message.message_id}</Badge><span>{message.from}</span></div>
        <h3>{message.subject}</h3><p>{message.body}</p>
        <button className="primary" onClick={() => onSelect(message.message_id)}>查看并处理</button>
      </article>)}
    </div>
  </section>;
}