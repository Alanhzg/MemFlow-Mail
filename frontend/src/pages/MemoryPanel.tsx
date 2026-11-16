import { useState } from "react";
import type { MemoryRecord } from "../types";
import Badge from "../components/Badge";

export default function MemoryPanel({
  memories,
  total,
  loading,
  onLoadMore,
  busy,
  onCreate,
  onUpdate,
  onDelete,
}: {
  memories: MemoryRecord[];
  total: number;
  loading: boolean;
  onLoadMore: () => Promise<void>;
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
      <div className="section-heading"><div><h2>添加一条长期记忆</h2><p>直接用自然语言告诉系统以后应该怎么回复或处理邮件。</p></div><Badge tone="info">{memories.length < total ? `已显示 ${memories.length} / ${total} 条` : `${total} 条记忆`}</Badge></div>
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
    {memories.length < total && <div className="actions"><button className="secondary" disabled={loading} onClick={() => void onLoadMore()}>{loading ? "加载中…" : `加载更多（还有 ${total - memories.length} 条）`}</button></div>}
  </section>;
}
