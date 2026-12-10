import { useState } from "react";
import type { ApprovalTask } from "../types";
import { priorityLabel, reasonLabel, riskLabel } from "../labels";
import Badge from "../components/Badge";
import Icon from "../components/Icon";
import { visibleDraftBody } from "../drafts";

export default function ApprovalList({ tasks, busy, onDecide }: { tasks: ApprovalTask[]; busy: boolean; onDecide: (task: ApprovalTask, approved: boolean, draft: string, feedback: string) => Promise<void> }) {
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [feedback, setFeedback] = useState<Record<string, string>>({});
  const [selectedThread, setSelectedThread] = useState(tasks[0]?.thread_id ?? "");
  if (tasks.length === 0) return <section className="panel empty approval-empty"><Icon name="approval" /><h2>没有待审批任务</h2><p>需要回复或必须人工处理的邮件会出现在这里。</p></section>;

  const task = tasks.find((item) => item.thread_id === selectedThread) ?? tasks[0];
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
  const citations = task.request.draft_citations ?? [];
  const usedCitations = citations.filter((item) => item.used);
  const unusedCitations = citations.filter((item) => !item.used);

  return <section className="approval-workspace">
    <aside className="approval-queue">
      <header><strong>待处理</strong><span>{tasks.length}</span></header>
      {tasks.map((item) => {
        const itemPriority = item.request.priority ?? "normal";
        return <button className={item.thread_id === task.thread_id ? "approval-queue-item selected" : "approval-queue-item"} key={item.task_id} onClick={() => setSelectedThread(item.thread_id)}>
          <span className="sender-avatar">{(item.request.original_email?.from_name || item.request.payload.to || "邮").slice(0, 1)}</span>
          <span><strong>{item.request.original_email?.from_name || item.request.payload.to}</strong><b>{item.request.original_email?.subject || item.request.payload.subject}</b><small>{item.request.action === "send_email" ? "待发送" : "待人工处理"} · {priorityLabel(itemPriority)}</small></span>
          <Icon name="chevronRight" />
        </button>;
      })}
      <div className="queue-note"><Icon name="check" /><p>处理完当前审批后，新的请求会继续出现在这里。</p></div>
    </aside>

    <article className="approval-decision">
      <header className="decision-summary">
        <div><span>收件人</span><strong>{task.request.payload.to}</strong></div>
        <div><span>主题</span><strong>{task.request.payload.subject}</strong></div>
        <div className="decision-badges"><Badge tone={priority === "urgent" ? "danger" : priority === "high" ? "warning" : "info"} title={priority}>{priorityLabel(priority)}</Badge><Badge tone={task.request.risk_level === "high" ? "danger" : "warning"} title={task.request.risk_level}>{riskLabel(task.request.risk_level)}</Badge></div>
      </header>

      {task.request.draft_warning && <div className="inline-warning"><strong>草稿已安全回退</strong><span>{task.request.draft_warning}</span></div>}

      {detectedTasks.length > 0 && <section className="decision-tasks"><h3><Icon name="tasks" />AI 提取的待办任务 <span>{detectedTasks.length}</span></h3>{detectedTasks.map((item) => <div key={item.task_id}><span><i />{item.title}</span>{item.due_text && <Badge tone="warning">截止：{item.due_text}{item.due_at ? `（${item.due_at}）` : ""}</Badge>}</div>)}<small>仅从来信中的明确请求提取，请在回复前核对。</small></section>}

      <section className="draft-editor">
        <div className="editor-heading"><h3><Icon name="mail" />{isSend ? "回复草稿" : "人工回复内容"}</h3><span>{draft.length} 字</span></div>
        <textarea data-testid="approval-draft" rows={9} value={draft} onChange={(event) => setDrafts({ ...drafts, [task.thread_id]: event.target.value })} placeholder={isSend ? "检查并修改模型生成的回复" : "系统不会为高风险邮件自动生成草稿。如需回复，请在这里亲自填写完整正文。"} />
      </section>

      <section className="draft-citations" data-testid="draft-citations">
        <h3><Icon name="trace" />本稿依据 <span>{usedCitations.length}</span></h3>
        {citations.length === 0 && <p className="citations-empty">本稿未引用记忆，也未使用本地资料。</p>}
        {usedCitations.length > 0 && <ul>
          {usedCitations.map((item) => <li key={item.kind + item.id}>
            <Badge tone={item.kind === "document" ? "warning" : "info"}>{item.kind === "document" ? "资料" : "记忆"}</Badge>
            <span>{item.snippet ?? item.title ?? item.id}</span>
            <small>{item.reason}</small>
          </li>)}
        </ul>}
        {unusedCitations.length > 0 && <details className="citations-unused">
          <summary>未体现在正文的依据 <span>{unusedCitations.length}</span></summary>
          <ul>
            {unusedCitations.map((item) => <li key={item.kind + item.id}>
              <Badge tone="warning">{item.kind === "document" ? "资料" : "记忆"}</Badge>
              <span>{item.snippet ?? item.title ?? item.id}</span>
              <small>{item.reason}</small>
            </li>)}
          </ul>
        </details>}
      </section>

      {plan && <section className="plan-stepper"><h3><Icon name="trace" />处理计划</h3><div>{plan.steps.map((step, index) => <div className="plan-step" key={step.order}><span>{index < Math.max(0, plan.steps.length - 2) ? <Icon name="check" /> : step.order}</span><strong>{step.tool_label}</strong><small>{step.requires_approval ? "需人工批准" : step.action}</small></div>)}</div></section>}

      <details className="decision-details">
        <summary><span><Icon name="mail" />原始邮件</span><Icon name="chevronRight" /></summary>
        {originalEmail ? <div className="details-content original-email"><div className="message-heading"><div><span>FROM</span><strong>{originalEmail.from_name ? originalEmail.from_name + " <" + originalEmail.from + ">" : originalEmail.from}</strong></div></div><h3>{originalEmail.subject}</h3><div className="message-body">{originalEmail.body}</div></div> : <div className="details-content">旧审批任务未保存原始邮件快照。</div>}
      </details>

      <details className="decision-details">
        <summary><span><Icon name="memory" />使用的记忆与依据</span><Icon name="chevronRight" /></summary>
        <div className="details-content">
          <div className="priority-reasons"><strong>{priorityLabel(priority)}</strong><span>{priorityReasons.map((reason) => reason.label).join("；")}</span></div>
          <div className="reason-row">{task.request.reason_codes.map((reason) => <Badge key={reason} title={reason}>{reasonLabel(reason)}</Badge>)}</div>
          {relevantEvidence.length > 0 && <div className="memory-evidence"><strong>与本次邮件强相关的记忆</strong>{relevantEvidence.map((item) => <div key={item.memory_id}><div><Badge tone="info">{item.memory_type}</Badge><span>{item.content}</span></div><small>匹配：{item.match_reason === "same_contact" ? "同一联系人" : item.match_reason === "related_topic" ? "相关主题" : "通用偏好"} · 来源：{item.source_type} / {item.source_id}{item.score !== undefined ? " · 匹配分 " + item.score.toFixed(2) : ""}</small></div>)}</div>}
          {generalPreferences.length > 0 && <div className="memory-evidence"><strong>用户设置的通用偏好</strong>{generalPreferences.map((item) => <div key={item.memory_id}><div><Badge tone="info">{item.memory_type}</Badge><span>{item.content}</span></div><small>适用于当前邮箱 · 来源：{item.source_type} / {item.source_id}</small></div>)}</div>}
          {backgroundRules.length > 0 && <div className="memory-evidence background-rules"><strong>系统背景规则</strong>{backgroundRules.map((item) => <div key={item.memory_id}><div><Badge tone="warning">{item.memory_type}</Badge><span>{item.content}</span></div><small>规则来源：{item.source_type} / {item.source_id}</small></div>)}</div>}
        </div>
      </details>

      <details className="decision-details feedback-details">
        <summary><span><Icon name="sparkle" />告诉系统这次应该学到什么（可选）</span><Icon name="chevronRight" /></summary>
        <div className="details-content"><input value={feedback[task.thread_id] ?? ""} onChange={(event) => setFeedback({ ...feedback, [task.thread_id]: event.target.value })} placeholder="例如：给老师回复时先明确交付日期" /></div>
      </details>

      <footer className="decision-actions"><p><Icon name="risk" />{isSend ? "只有在你批准后，系统才会发送这封邮件。" : "高风险邮件不会自动生成或发送回复。"}</p><div><button className="secondary danger" disabled={busy} onClick={() => void onDecide(task, false, draft, feedback[task.thread_id] ?? "")}>{isSend ? "拒绝，不发送" : "暂不处理"}</button>{!isSend && <button className="secondary" disabled={busy} onClick={() => void onDecide(task, true, "", feedback[task.thread_id] ?? "")}>不发送，仅标记已处理</button>}<button className="primary" disabled={busy || (!isSend && !draft.trim())} onClick={() => void onDecide(task, true, draft, feedback[task.thread_id] ?? "")}>{isSend ? "批准并发送" : "发送我写的回复"}</button></div></footer>
    </article>
  </section>;
}
