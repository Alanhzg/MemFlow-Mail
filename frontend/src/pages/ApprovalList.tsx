import { useState } from "react";
import type { ApprovalTask } from "../types";
import { priorityLabel, reasonLabel, riskLabel } from "../labels";
import Badge from "../components/Badge";
import { visibleDraftBody } from "../drafts";

export default function ApprovalList({ tasks, busy, onDecide }: { tasks: ApprovalTask[]; busy: boolean; onDecide: (task: ApprovalTask, approved: boolean, draft: string, feedback: string) => Promise<void> }) {
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState<Record<string, string>>({});
  if (tasks.length === 0) return <section className="panel empty"><h2>没有待审批任务</h2><p>需要回复或必须人工处理的邮件会出现在这里。</p></section>;
  return <section className="stack">{tasks.map((task) => {
    const displayOriginal = visibleDraftBody(task.request.payload.body);
    const draft = drafts[task.thread_id] ?? displayOriginal;
    const isSend = task.request.action === "send_email";
    const evidence = task.request.memory_evidence ?? [];
    const relevantEvidence = evidence.filter((item) => item.evidence_group === "relevant" || !item.evidence_group);
    const generalPreferences = evidence.filter((item) => item.evidence_group === "general_preference");
    const backgroundRules = evidence.filter((item) => item.evidence_group === "background_rule");
    const detectedTasks = task.request.detected_tasks ?? [];
    const priority = task.request.priority ?? "normal";
    const priorityReasons = task.request.priority_reasons ?? [];
    const plan = task.request.plan;
    const originalEmail = task.request.original_email;
    return <article className="panel approval-card" key={task.task_id}>
      <div className="section-heading"><div><h2>{isSend ? "发送邮件审批" : "高风险人工处理"}</h2><p>{task.request.payload.subject}</p><small>{task.thread_id}</small></div><div className="reason-row"><Badge tone={priority === "urgent" ? "danger" : priority === "high" ? "warning" : "info"} title={priority}>{priorityLabel(priority)}</Badge><Badge tone={task.request.risk_level === "high" ? "danger" : "warning"} title={task.request.risk_level}>{riskLabel(task.request.risk_level)}</Badge></div></div>
      {originalEmail && <div className="original-email">
        <strong>原始邮件</strong>
        <div className="message-heading"><div><span>FROM</span><strong>{originalEmail.from_name ? originalEmail.from_name + " <" + originalEmail.from + ">" : originalEmail.from}</strong></div></div>
        <h3>{originalEmail.subject}</h3>
        <div className="message-body">{originalEmail.body}</div>
      </div>}
      {task.request.draft_warning && <div className="inline-warning"><strong>草稿已安全回退</strong><span>{task.request.draft_warning}</span></div>}
      {plan && <div className="action-plan"><strong>处理计划：{plan.goal}</strong><ol>{plan.steps.map((step) => <li key={step.order}><div><span>{step.tool_label}</span>{step.requires_approval && <Badge tone="warning">需人工批准</Badge>}</div><p>{step.action}</p><small>{step.reason}</small></li>)}</ol></div>}
      {detectedTasks.length > 0 && <div className="detected-tasks"><strong>邮件中的明确待办</strong><ul>{detectedTasks.map((item) => <li key={item.task_id}><span>{item.title}</span>{item.due_text && <Badge tone="warning">截止：{item.due_text}{item.due_at ? `（${item.due_at}）` : ""}</Badge>}</li>)}</ul><small>仅从来信中的明确请求提取，请在回复前核对。</small></div>}
      <div className="priority-reasons"><strong>{priorityLabel(priority)}</strong><span>{priorityReasons.map((reason) => reason.label).join("；")}</span></div>
      <div className="reason-row">{task.request.reason_codes.map((reason) => <Badge key={reason} title={reason}>{reasonLabel(reason)}</Badge>)}</div>
      <label>{isSend ? "回复草稿" : "人工回复内容（可选）"}<textarea data-testid="approval-draft" rows={7} value={draft} onChange={(event) => setDrafts({ ...drafts, [task.thread_id]: event.target.value })} placeholder={isSend ? "检查并修改模型生成的回复" : "系统不会为高风险邮件自动生成草稿。如需回复，请在这里亲自填写完整正文。"} /></label>
      {relevantEvidence.length > 0 && <div className="memory-evidence"><strong>与本次邮件强相关的记忆</strong>{relevantEvidence.map((item) => <div key={item.memory_id}><div><Badge tone="info">{item.memory_type}</Badge><span>{item.content}</span></div><small>匹配：{item.match_reason === "same_contact" ? "同一联系人" : item.match_reason === "related_topic" ? "相关主题" : "通用偏好"} · 来源：{item.source_type} / {item.source_id}{item.score !== undefined ? " · 匹配分 " + item.score.toFixed(2) : ""}</small></div>)}</div>}
      {generalPreferences.length > 0 && <div className="memory-evidence"><strong>用户设置的通用偏好</strong>{generalPreferences.map((item) => <div key={item.memory_id}><div><Badge tone="info">{item.memory_type}</Badge><span>{item.content}</span></div><small>适用于当前邮箱 · 来源：{item.source_type} / {item.source_id}</small></div>)}</div>}
      {backgroundRules.length > 0 && <div className="memory-evidence background-rules"><strong>系统背景规则</strong>{backgroundRules.map((item) => <div key={item.memory_id}><div><Badge tone="warning">{item.memory_type}</Badge><span>{item.content}</span></div><small>规则来源：{item.source_type} / {item.source_id}</small></div>)}</div>}
      <label>告诉系统这次应该学到什么（可选）<input value={feedback[task.thread_id] ?? ""} onChange={(event) => setFeedback({ ...feedback, [task.thread_id]: event.target.value })} placeholder="例如：给老师回复时先明确交付日期" /></label>
      <p className="action-hint">{isSend ? "请先检查收件人和正文。点击“批准并发送”后会发送真实邮件。" : "系统不会自动回复高风险邮件。填写正文后可由你明确发送，也可以只标记为已人工处理。"}</p>
      <div className="actions"><button className="secondary danger" disabled={busy} onClick={() => void onDecide(task, false, draft, feedback[task.thread_id] ?? "")}>{isSend ? "拒绝，不发送" : "暂不处理"}</button>{!isSend && <button className="secondary" disabled={busy} onClick={() => void onDecide(task, true, "", feedback[task.thread_id] ?? "")}>不发送，仅标记已处理</button>}<button className="primary" disabled={busy || (!isSend && !draft.trim())} onClick={() => void onDecide(task, true, draft, feedback[task.thread_id] ?? "")}>{isSend ? "批准并发送" : "发送我写的回复"}</button></div>
    </article>;
  })}</section>;
}
