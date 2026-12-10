import type { AgentRun, AgentRunSummary, TraceEvent } from "../types";
import { classificationLabel, nodeLabel, priorityLabel, riskLabel, statusLabel } from "../labels";
import Badge from "../components/Badge";
import Icon from "../components/Icon";

function formatTime(value?: string) {
  return value ? new Date(value).toLocaleString("zh-CN", { hour12: false }) : "—";
}

function eventDescription(event: TraceEvent) {
  if (event.node === "triage_email") return String(event.reason ?? "已完成分类");
  if (event.node === "extract_tasks") return Number(event.task_count ?? 0) > 0 ? `识别到 ${String(event.task_count)} 项明确待办，其中 ${String(event.due_count ?? 0)} 项带截止时间` : "未识别到明确待办";
  if (event.node === "plan_actions") return `制定 ${String(event.step_count ?? 0)} 步计划：${String(event.goal ?? "处理邮件")}`;
  if (event.node === "revise_plan") return `风险升级后修订为 ${String(event.step_count ?? 0)} 步人工处理计划`;
  if (event.node === "assess_priority") return `评估为${priorityLabel(String(event.priority ?? "normal"))}`;
  if (event.node === "retrieve_memory") return `找到 ${Array.isArray(event.memory_ids) ? event.memory_ids.length : 0} 条相关记忆`;
  if (event.node === "apply_memory_rules") return event.elevated ? "安全规则已提高风险等级" : "未触发额外风险提升";
  if (event.node === "retrieve_documents") {
    if (event.error) return `资料检索失败（${String(event.error)}），本轮按无资料处理`;
    const docCount = Number(event.count ?? 0);
    return docCount > 0 ? `找到 ${docCount} 份可参考的本地资料` : "未找到可参考的本地资料";
  }
  if (event.node === "suggest_calendar") return event.detected ? "识别到明确时间的日程建议" : "未识别到需要创建的日程";
  if (event.node === "draft_reply") {
    if (event.warning) return String(event.warning);
    const appliedCount = Array.isArray(event.applied_memory_ids) ? event.applied_memory_ids.length : 0;
    return `使用 ${String(event.provider ?? "本地模型")} 生成草稿${appliedCount > 0 ? `，应用 ${appliedCount} 条记忆` : "，未应用记忆"}`;
  }
  if (event.node === "review_action") return `人工决定：${statusLabel(String(event.decision ?? "pending"))}`;
  if (event.node === "execute_mock_action") return `最终操作：${statusLabel(String(event.action_status ?? "skipped"))}`;
  if (event.node === "update_memory") return event.candidate_memory_created ? "已形成一条待确认记忆" : "未新增长期记忆";
  return statusLabel(event.status);
}

export default function TracePanel({
  runs,
  total,
  loading,
  selectedRunId,
  selectedRun,
  onSelect,
  onLoadMore,
}: {
  runs: AgentRunSummary[];
  total: number;
  loading: boolean;
  selectedRunId: string;
  selectedRun?: AgentRun;
  onSelect: (threadId: string) => void;
  onLoadMore: () => Promise<void>;
}) {
  const hasMore = runs.length < total;
  const email = selectedRun?.state.email as { subject?: string; from?: string; from_name?: string } | undefined;
  const trace = selectedRun?.state.trace_events ?? [];
  const triage = trace.find((event) => event.node === "triage_email");
  const memories = (selectedRun?.state.retrieved_memories ?? []) as Array<{ memory_id: string; content?: string; match_reason?: string }>;
  const execution = selectedRun?.state.execution_result;
  const detectedTasks = selectedRun?.state.detected_tasks ?? [];
  const plan = selectedRun?.state.plan;

  return <section className="panel trace-panel">
    <div className="section-heading"><div><h2>执行轨迹</h2><p>展示可审计的输入、路由依据和结果，不展示模型隐藏思维链。</p></div><select value={selectedRunId} onChange={(event) => onSelect(event.target.value)}>{runs.map((run) => <option key={run.thread_id} value={run.thread_id}>{run.email_subject ?? run.email_id} · {formatTime(run.updated_at)}</option>)}</select></div>
    {hasMore && <div className="actions"><button className="secondary" disabled={loading} onClick={() => void onLoadMore()}>{loading ? "加载中…" : `加载更早的运行记录（还有 ${total - runs.length} 条）`}</button></div>}
    {!selectedRun ? <div className="empty">尚无运行记录</div> : <>
      <div className="trace-overview">
        <div><span>邮件主题</span><strong>{email?.subject ?? selectedRun.email_id}</strong><small>{email?.from_name || email?.from || "未知发件人"}</small></div>
        <div><span>运行时间</span><strong>{formatTime(selectedRun.updated_at)}</strong><small>{selectedRun.thread_id}</small></div>
        <div><span>路由原因</span><strong>{String(triage?.reason ?? "未记录分类原因")}</strong><small>决定后续是否生成草稿或进入审批</small></div>
        <div><span>最终执行</span><strong>{execution ? statusLabel(execution.status) : selectedRun.status === "pending_approval" ? "等待你的审批" : "无需外部操作"}</strong><small>{execution?.executed ? "已调用邮件发送 Provider" : "未发送邮件"}</small></div>
      </div>
      <div className="summary-row"><Badge tone="info" title={selectedRun.classification}>{classificationLabel(selectedRun.classification)}</Badge><Badge tone={selectedRun.state.priority === "urgent" ? "danger" : selectedRun.state.priority === "high" ? "warning" : "info"} title={selectedRun.state.priority}>{priorityLabel(selectedRun.state.priority)}</Badge><Badge tone={selectedRun.risk_level === "high" ? "danger" : selectedRun.risk_level === "low" ? "success" : "warning"} title={selectedRun.risk_level}>{riskLabel(selectedRun.risk_level)}</Badge><Badge tone={selectedRun.status === "completed" ? "success" : "warning"} title={selectedRun.status}>{statusLabel(selectedRun.status)}</Badge></div>
      <div className="trace-workspace">
        <section className="trace-execution">
          <header className="trace-block-heading"><div><span>ACTIVITY</span><h3>实际执行过程</h3><p>按发生顺序记录每次判断、处理和人工操作。</p></div><strong>{trace.length} 个节点</strong></header>
          <div className="timeline">{trace.map((event, index) => <div className="timeline-item" key={event.node + "-" + index}><span>{index + 1}</span><div><strong title={event.node}>{nodeLabel(event.node)}</strong><small>{eventDescription(event)}</small></div></div>)}</div>
          {plan && <details className="trace-plan-details">
            <summary><span><Icon name="trace" /><span><strong>工具执行计划</strong><small>{plan.steps.length} 个工具 · {plan.goal}</small></span></span><span>按需查看</span></summary>
            <div className="trace-plan-steps">{plan.steps.map((step, index) => <div className="trace-plan-step" key={step.order}><span>{index + 1}</span><div><div><strong>{step.tool_label}</strong><code>{step.tool}</code>{step.requires_approval && <Badge tone="warning">需人工批准</Badge>}</div><p>{step.action}</p><small>{step.reason}</small></div></div>)}</div>
          </details>}
        </section>
        <aside className="trace-evidence">
          <header className="trace-block-heading"><div><span>EVIDENCE</span><h3>本次处理依据</h3><p>汇总影响判断和回复的关键信息。</p></div></header>
          <section className="trace-evidence-section"><h4><Icon name="sparkle" />优先级依据</h4><p>{(selectedRun.state.priority_reasons ?? []).map((reason) => reason.label).join("；") || "没有额外的优先级提升依据。"}</p></section>
          <section className="trace-evidence-section"><h4><Icon name="approval" />邮件待办 <span>{detectedTasks.length}</span></h4>{detectedTasks.length === 0 ? <p>邮件没有提出明确待办。</p> : <ul>{detectedTasks.map((task) => <li key={task.task_id}><strong>{task.title}</strong><small>{task.due_text ? `截止：${task.due_text}${task.due_at ? `（${task.due_at}）` : ""}` : "未写明截止时间"}</small></li>)}</ul>}</section>
          <section className="trace-evidence-section"><h4><Icon name="memory" />相关记忆 <span>{memories.length}</span></h4>{memories.length === 0 ? <p>没有召回会影响本次处理的记忆。</p> : <ul>{memories.map((memory) => <li key={memory.memory_id}><strong>{memory.content ?? memory.memory_id}</strong><small>{memory.match_reason === "same_contact" ? "同一联系人" : memory.match_reason === "related_topic" ? "相关主题" : memory.match_reason === "background_rule" ? "系统背景规则" : "通用偏好"}</small></li>)}</ul>}</section>
        </aside>
      </div>
      <details><summary>查看完整结构化状态（技术信息）</summary><pre>{JSON.stringify(selectedRun.state, null, 2)}</pre></details>
    </>}
  </section>;
}
