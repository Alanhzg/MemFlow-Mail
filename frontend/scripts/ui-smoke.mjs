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
        payload: { to: "teacher@example.com", subject: "Re: 项目进度", body: "草稿正文" },
        original_email: { from: "teacher@example.com", from_name: "王老师", subject: "项目进度", body: "原邮件正文" },
        used_memories: ["memory-relevant", "memory-rule"],
        memory_evidence: [
          { memory_id: "memory-relevant", memory_type: "semantic", content: "简短正式", source_type: "fixture", source_id: "fixture:1", evidence_group: "relevant", match_reason: "same_contact" },
          { memory_id: "memory-rule", memory_type: "procedural", content: "敏感操作需审批", source_type: "system_policy", source_id: "policy:1", evidence_group: "background_rule" },
        ],
      },
    }], busy: false, onDecide: noop,
  }));
  assert.match(approvalHtml, /原邮件正文/);
  assert.match(approvalHtml, /将向外部联系人发送邮件/);
  assert.match(approvalHtml, /中风险/);

  const start = new Date();
  start.setHours(start.getHours() + 1, 0, 0, 0);
  const end = new Date(start.getTime() + 60 * 60 * 1000);
  const approvedEvent = { event_id: "event-1", title: "已批准会议", start_at: start.toISOString(), end_at: end.toISOString(), timezone: "Asia/Shanghai", attendees: [], description: "" };
  const pendingEvent = { title: "待审批会议", start_at: start.toISOString(), end_at: end.toISOString(), timezone: "Asia/Shanghai", attendees: [], description: "" };
  const calendarHtml = renderToStaticMarkup(React.createElement(CalendarPanel, {
    approvals: [{ task_id: "calendar-pending", action: "create", status: "pending", event: pendingEvent }],
    events: [approvedEvent], busy: false, onPropose: noop, onDecide: noop,
  }));
  assert.match(calendarHtml, /待审批会议/);
  assert.match(calendarHtml, /待审批 · 有冲突/);
  assert.match(calendarHtml, /存在冲突/);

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
      execution_result: { executed: true, status: "sent" },
      trace_events: [
        { node: "parse_email", status: "completed" },
        { node: "triage_email", status: "completed", reason: "邮件包含需要回复的请求" },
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

  console.log("UI smoke: pagination, Chinese labels, connection feedback, calendar conflicts, and trace explanation rendered successfully.");
} finally {
  await server.close();
}
