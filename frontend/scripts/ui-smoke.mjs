import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const server = await createServer({ server: { middlewareMode: true }, appType: "custom" });

try {
  const { default: AccountPanel } = await server.ssrLoadModule("/src/pages/AccountPanel.tsx");
  const { default: ApprovalList } = await server.ssrLoadModule("/src/pages/ApprovalList.tsx");
  const { default: CalendarPanel } = await server.ssrLoadModule("/src/pages/CalendarPanel.tsx");
  const { default: InboxPanel } = await server.ssrLoadModule("/src/pages/InboxPanel.tsx");
  const { default: MemoryPanel } = await server.ssrLoadModule("/src/pages/MemoryPanel.tsx");
  const { default: TracePanel } = await server.ssrLoadModule("/src/pages/TracePanel.tsx");
  const { visibleDraftBody, approvalDecision } = await server.ssrLoadModule("/src/drafts.ts");

  const legacyTask = {
    thread_id: "legacy-draft",
    request: { payload: { body: "回复正文\n\n（已应用偏好：简短正式）" } },
  };
  assert.equal(visibleDraftBody(legacyTask.request.payload.body), "回复正文");
  assert.deepEqual(approvalDecision(legacyTask, true, "回复正文", ""), { decision: "approve" });
  assert.deepEqual(approvalDecision(legacyTask, true, "我修改了回复", ""), {
    decision: "approve", edited_draft: "我修改了回复",
  });

  const noop = async () => {};
  const accountHtml = renderToStaticMarkup(React.createElement(AccountPanel, {
    account: { connected: true, provider: "qq", email_address: "st***@qq.com", status: "connected", sync: { status: "success" } },
    busy: false,
    connectionFeedback: { state: "success", message: "连接测试成功" },
    onBind: noop,
    onTest: noop,
    onSync: noop,
    onUnbind: noop,
  }));
  assert.match(accountHtml, /测试连接/);
  assert.match(accountHtml, /连接测试成功/);
  assert.match(accountHtml, /已连接/);

  const inboxHtml = renderToStaticMarkup(React.createElement(InboxPanel, {
    connected: true,
    messages: [{ message_id: "mail-1", from: "teacher@example.com", subject: "项目进度", body: "请同步进度" }],
    total: 25,
    hasMore: true,
    appliedQuery: "项目",
    loading: false,
    onSearch: () => {},
    onLoadMore: noop,
    onSelect: () => {},
  }));
  assert.match(inboxHtml, /输入主题、发件人或邮箱地址/);
  assert.match(inboxHtml, /已显示 1 \/ 25 封/);
  assert.match(inboxHtml, /加载更多/);

  const approvalHtml = renderToStaticMarkup(React.createElement(ApprovalList, {
    tasks: [{
      task_id: "approval-smoke", thread_id: "thread-smoke", status: "pending",
      request: {
        action: "send_email", risk_level: "medium", reason_codes: ["SEND_EXTERNAL_MESSAGE"],
        priority: "high", priority_reasons: [{ code: "DUE_SOON", label: "最近截止日期还有 2 天" }],
        plan: { goal: "生成一份可审核的回复草稿", classification: "DRAFT", task_count: 1, steps: [
          { order: 1, tool: "model.draft", tool_label: "生成回复草稿", action: "生成可编辑的回复草稿", reason: "邮件需要回复", effect: "compute", requires_approval: false, status: "planned" },
          { order: 2, tool: "mail.send", tool_label: "发送邮件", action: "仅在用户批准后发送最终正文", reason: "这是有外部副作用的操作", effect: "external_write", requires_approval: true, status: "planned" },
        ] },
        payload: { to: "teacher@example.com", subject: "Re: 项目进度", body: "草稿正文" },
        original_email: { from: "teacher@example.com", from_name: "王老师", subject: "项目进度", body: "原邮件正文" },
        detected_tasks: [{ task_id: "task-1", title: "提交演示版本", due_text: "周五前", due_at: "2026-10-02", source: "email_explicit_request", status: "open" }],
        used_memories: ["memory-relevant", "memory-general", "memory-rule"],
        memory_evidence: [
          { memory_id: "memory-relevant", memory_type: "semantic", content: "简短正式", source_type: "fixture", source_id: "fixture:1", evidence_group: "relevant", match_reason: "same_contact" },
          { memory_id: "memory-general", memory_type: "semantic", content: "所有回复先给结论", source_type: "user_explicit", source_id: "user:1", evidence_group: "general_preference", match_reason: "general_preference" },
          { memory_id: "memory-rule", memory_type: "procedural", content: "敏感操作需审批", source_type: "system_policy", source_id: "policy:1", evidence_group: "background_rule" },
        ],
      },
    }], busy: false, onDecide: noop,
  }));
  assert.match(approvalHtml, /原邮件正文/);
  assert.match(approvalHtml, /将向外部联系人发送邮件/);
  assert.match(approvalHtml, /中风险/);
  assert.match(approvalHtml, /用户设置的通用偏好/);
  assert.match(approvalHtml, /AI 提取的待办任务/);
  assert.match(approvalHtml, /截止：周五前/);
  assert.match(approvalHtml, /高优先级/);
  assert.match(approvalHtml, /最近截止日期还有 2 天/);
  assert.match(approvalHtml, /处理计划/);
  assert.match(approvalHtml, /需人工批准/);
  const legacyHtml = renderToStaticMarkup(React.createElement(ApprovalList, {
    tasks: [{ ...legacyTask, task_id: "legacy-task", status: "pending", request: {
      ...legacyTask.request, action: "send_email", risk_level: "medium", reason_codes: [],
      payload: { ...legacyTask.request.payload, to: "teacher@example.com", subject: "Re: 项目进度" },
      used_memories: [],
    } }], busy: false, onDecide: noop,
  }));
  assert.match(legacyHtml, /回复正文/);
  assert.doesNotMatch(legacyHtml, /已应用偏好：简短正式/);

  const start = new Date();
  start.setHours(start.getHours() + 1, 0, 0, 0);
  const end = new Date(start.getTime() + 60 * 60 * 1000);
  const approvedEvent = { event_id: "event-1", title: "已批准会议", start_at: start.toISOString(), end_at: end.toISOString(), timezone: "Asia/Shanghai", attendees: [], description: "" };
  const pendingEvent = { title: "待审批会议", start_at: start.toISOString(), end_at: end.toISOString(), timezone: "Asia/Shanghai", attendees: [], description: "" };
  const calendarHtml = renderToStaticMarkup(React.createElement(CalendarPanel, {
    approvals: [{ task_id: "calendar-pending", action: "create", status: "pending", event: pendingEvent }],
    events: [approvedEvent], busy: false, onFindFreeSlots: async () => [], onPropose: noop, onDecide: noop,
  }));
  assert.match(calendarHtml, /待审批会议/);
  assert.match(calendarHtml, /待审批 · 有冲突/);
  assert.match(calendarHtml, /存在冲突/);
  assert.match(calendarHtml, /查询空闲时段/);
  assert.match(calendarHtml, /所需时长/);

  const memoryHtml = renderToStaticMarkup(React.createElement(MemoryPanel, {
    memories: [{ memory_id: "candidate-smoke", account_id: "account-mock", memory_type: "semantic", content: "候选偏好", source_type: "approval_feedback", source_id: "approval:smoke", confidence: 0.4, importance: 0.55, status: "candidate", version: 1, evidence_count: 1, structured_value: {} }],
    busy: false, onCreate: noop, onUpdate: noop, onDelete: noop,
  }));
  assert.match(memoryHtml, /确认并启用/);

  const run = {
    thread_id: "thread-smoke", email_id: "mail-smoke", status: "completed", classification: "DRAFT", risk_level: "medium",
    state: {
      thread_id: "thread-smoke",
      email: { subject: "项目进度", from: "teacher@example.com", from_name: "王老师" },
      retrieved_memories: [{ memory_id: "memory-1", content: "回复简短正式", match_reason: "same_contact" }],
      detected_tasks: [{ task_id: "task-1", title: "提交演示版本", due_text: "周五前", due_at: "2026-10-02", source: "email_explicit_request", status: "open" }],
      priority: "high",
      priority_reasons: [{ code: "DUE_SOON", label: "最近截止日期还有 2 天" }],
      plan: { goal: "生成一份可审核的回复草稿", classification: "DRAFT", task_count: 1, steps: [
        { order: 1, tool: "model.draft", tool_label: "生成回复草稿", action: "生成可编辑的回复草稿", reason: "邮件需要回复", effect: "compute", requires_approval: false, status: "planned" },
        { order: 2, tool: "mail.send", tool_label: "发送邮件", action: "仅在用户批准后发送最终正文", reason: "这是有外部副作用的操作", effect: "external_write", requires_approval: true, status: "planned" },
      ] },
      execution_result: { executed: true, status: "sent" },
      trace_events: [
        { node: "parse_email", status: "completed" },
        { node: "triage_email", status: "completed", reason: "邮件包含需要回复的请求" },
        { node: "extract_tasks", status: "completed", task_count: 1, due_count: 1 },
        { node: "plan_actions", status: "completed", step_count: 2, goal: "生成一份可审核的回复草稿" },
        { node: "assess_priority", status: "completed", priority: "high", reason_codes: ["DUE_SOON"] },
      ],
    },
    created_at: "2026-09-22T00:00:00+00:00", updated_at: "2026-09-22T00:00:00+00:00",
  };
  const traceHtml = renderToStaticMarkup(React.createElement(TracePanel, {
    runs: [run], selectedRunId: "thread-smoke", selectedRun: run, onSelect: () => {},
  }));
  assert.match(traceHtml, /邮件主题/);
  assert.match(traceHtml, /路由原因/);
  assert.match(traceHtml, /回复简短正式/);
  assert.match(traceHtml, /已发送/);
  assert.match(traceHtml, /建议回复/);
  assert.match(traceHtml, /识别到 1 项明确待办/);
  assert.match(traceHtml, /评估为高优先级/);
  assert.match(traceHtml, /工具执行计划/);
  assert.match(traceHtml, /mail.send/);
  assert.match(traceHtml, /制定 2 步计划/);

  console.log("UI smoke: pagination, legacy drafts, Chinese labels, free slots, calendar conflicts, and trace explanation rendered successfully.");
} finally {
  await server.close();
}
