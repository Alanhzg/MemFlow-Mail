import { useEffect, useState } from "react";
import type { MailMessage } from "../types";
import Badge from "../components/Badge";

export default function InboxPanel({
  connected,
  messages,
  total,
  hasMore,
  appliedQuery,
  loading,
  onSearch,
  onLoadMore,
  onSelect,
}: {
  connected: boolean;
  messages: MailMessage[];
  total: number;
  hasMore: boolean;
  appliedQuery: string;
  loading: boolean;
  onSearch: (query: string) => void;
  onLoadMore: () => Promise<void>;
  onSelect: (messageId: string) => void;
}) {
  const [query, setQuery] = useState(appliedQuery);
  useEffect(() => setQuery(appliedQuery), [appliedQuery]);

  return <section className="stack">
    <div className="intro"><h2>{connected ? "QQ 未读邮件" : "合成邮件队列"}</h2><p>{connected ? "邮件按页加载；可按主题、发件人姓名或邮箱地址搜索。" : "当前显示 Mock 邮件，同样支持分页和搜索。"}</p></div>
    <form className="inbox-search" onSubmit={(event) => { event.preventDefault(); onSearch(query.trim()); }}>
      <label>搜索邮件<input data-testid="inbox-search" type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="输入主题、发件人或邮箱地址" /></label>
      <button className="primary" disabled={loading} type="submit">搜索</button>
      {appliedQuery && <button className="secondary" disabled={loading} type="button" onClick={() => { setQuery(""); onSearch(""); }}>清除搜索</button>}
      <span className="inbox-count">已显示 {messages.length} / {total} 封</span>
    </form>
    {messages.length === 0 ? <div className="panel empty"><h3>没有找到邮件</h3><p>{appliedQuery ? "请尝试其他主题或发件人关键词。" : "同步后，新邮件会显示在这里。"}</p></div> : <div className="card-grid">
      {messages.map((message) => <article className="mail-card" data-message-id={message.message_id} key={message.message_id}>
        <div className="mail-meta"><Badge>{message.message_id}</Badge><span>{message.from_name || message.from}</span></div>
        <h3>{message.subject}</h3><p>{message.body}</p>
        <button className="primary" onClick={() => onSelect(message.message_id)}>查看并处理</button>
      </article>)}
    </div>}
    {hasMore && <button className="secondary load-more" disabled={loading} onClick={() => void onLoadMore()}>{loading ? "正在加载…" : `加载更多（剩余 ${total - messages.length} 封）`}</button>}
  </section>;
}
