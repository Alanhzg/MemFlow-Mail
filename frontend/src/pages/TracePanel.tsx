import type { AgentRun, TraceEvent } from "../types";
import { classificationLabel, nodeLabel, riskLabel, statusLabel } from "../labels";
import Badge from "../components/Badge";

function formatTime(value?: string) {
  return value ? new Date(value).toLocaleString("zh-CN", { hour12: false }) : "—";
}

function eventDescription(event: TraceEvent) {
  if (event.node === "triage_email") return String(event.reason ?? "已完成分类");
  if (event.node === "retrieve_memory") return `找到 ${Array.isArray(event.memory_ids) ? event.memory_ids.length : 0} 条相关记忆`;
  if (event.node === "apply_memory_rules") return event.elevated ? "安全规则已提高风险等级" : "未触发额外风险提升";
  if (event.node === "suggest_calendar") return event.detected ? "识别到明确时间的日程建议" : "未识别到需要创建的日程";
  if (event.node === "draft_reply") return event.warning ? String(event.warning) : `使用 ${String(event.provider ?? "本地模型")} 生成草稿`;
  if (event.node === "review_action") return `人工决定：${statusLabel(String(event.decision ?? "pending"))}`;
  if (event.node === "execute_mock_action") return `最终操作：${statusLabel(String(event.action_status ?? "skipped"))}`;
  if (event.node === "update_memory") return event.candidate_memory_created ? "已形成一条待确认记忆" : "未新增长期记忆";
  return statusLabel(event.status);
}

export default function TracePanel({
  runs,
  selectedRunId,
  selectedRun,
  onSelect,
}: {
  runs: AgentRun[];
  selectedRunId: string;
  selectedRun?: AgentRun;
  onSelect: (threadId: string) => void;
}) {
  const email = selectedRun?.state.email as { subject?: string; from?: string; from_name?: string } | undefined;
  const trace = selectedRun?.state.trace_events ?? [];
  const triage = trace.find((event) => event.node === "triage_email");
  const memories = (selectedRun?.state.retrieved_memories ?? []) as Array<{ memory_id: string; content?: string; match_reason?: string }>;
  const execution = selectedRun?.state.execution_result;

  return <section className="panel trace-panel">
    <div className="section-heading"><div><h2>执行轨迹</h2><p>展示可审计的输入、路由依据和结果，不展示模型隐藏思维链。</p></div><select value={selectedRunId} onChange={(event) => onSelect(event.target.value)}>{runs.map((run) => { const runEmail = run.state.email as { subject?: string } | undefined; return <option key={run.thread_id} value={run.thread_id}>{runEmail?.subject ?? run.email_id} · {formatTime(run.updated_at)}</option>; })}</select></div>
    {!selectedRun ? <div className="empty">尚无运行记录</div> : <>
      <div className="trace-overview">
        <div><span>邮件主题</span><strong>{email?.subject ?? selectedRun.email_id}</strong><small>{email?.from_name || email?.from || "未知发件人"}</small></div>
        <div><span>运行时间</span><strong>{formatTime(selectedRun.updated_at)}</strong><small>{selectedRun.thread_id}</small></div>
        <div><span>路由原因</span><strong>{String(triage?.reason ?? "未记录分类原因")}</strong><small>决定后续是否生成草稿或进入审批</small></div>
        <div><span>最终执行</span><strong>{execution ? statusLabel(execution.status) : selectedRun.status === "pending_approval" ? "等待你的审批" : "无需外部操作"}</strong><small>{execution?.executed ? "已调用邮件发送 Provider" : "未发送邮件"}</small></div>
      </div>
      <div className="summary-row"><Badge tone="info" title={selectedRun.classification}>{classificationLabel(selectedRun.classification)}</Badge><Badge tone={selectedRun.risk_level === "high" ? "danger" : selectedRun.risk_level === "low" ? "success" : "warning"} title={selectedRun.risk_level}>{riskLabel(selectedRun.risk_level)}</Badge><Badge tone={selectedRun.status === "completed" ? "success" : "warning"} title={selectedRun.status}>{statusLabel(selectedRun.status)}</Badge></div>
      <section className="trace-memories"><h3>本次使用的记忆</h3>{memories.length === 0 ? <p>没有召回会影响本次处理的记忆。</p> : <ul>{memories.map((memory) => <li key={memory.memory_id}><strong>{memory.content ?? memory.memory_id}</strong><span>{memory.match_reason === "same_contact" ? "同一联系人" : memory.match_reason === "related_topic" ? "相关主题" : memory.match_reason === "background_rule" ? "系统背景规则" : "通用偏好"}</span></li>)}</ul>}</section>
      <div className="timeline">{trace.map((event, index) => <div className="timeline-item" key={event.node + "-" + index}><span>{index + 1}</span><div><strong title={event.node}>{nodeLabel(event.node)}</strong><small>{eventDescription(event)}</small></div></div>)}</div>
      <details><summary>查看完整结构化状态（技术信息）</summary><pre>{JSON.stringify(selectedRun.state, null, 2)}</pre></details>
    </>}
  </section>;
}
