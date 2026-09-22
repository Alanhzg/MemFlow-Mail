import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const server = await createServer({
  server: { middlewareMode: true },
  appType: "custom",
});

try {
  const { default: ApprovalList } = await server.ssrLoadModule("/src/pages/ApprovalList.tsx");
  const { default: CalendarPanel } = await server.ssrLoadModule("/src/pages/CalendarPanel.tsx");
  const { default: MemoryPanel } = await server.ssrLoadModule("/src/pages/MemoryPanel.tsx");
  const { default: TracePanel } = await server.ssrLoadModule("/src/pages/TracePanel.tsx");

  const approvalHtml = renderToStaticMarkup(React.createElement(ApprovalList, {
    tasks: [{
      task_id: "approval-smoke",
      thread_id: "thread-smoke",
      status: "pending",
      request: {
        action: "send_email",
        risk_level: "medium",
        reason_codes: ["SEND_EXTERNAL_MESSAGE"],
        payload: { to: "teacher@example.com", subject: "Re: 项目进度", body: "草稿正文" },
        original_email: { from: "teacher@example.com", from_name: "王老师", subject: "项目进度", body: "原邮件正文" },
        used_memories: ["memory-relevant", "memory-rule"],
        memory_evidence: [
          { memory_id: "memory-relevant", memory_type: "semantic", content: "简短正式", source_type: "fixture", source_id: "fixture:1", evidence_group: "relevant", match_reason: "same_contact" },
          { memory_id: "memory-rule", memory_type: "procedural", content: "敏感操作需审批", source_type: "system_policy", source_id: "policy:1", evidence_group: "background_rule" },
        ],
      },
    }],
    busy: false,
    onDecide: async () => {},
  }));
  assert.match(approvalHtml, /原邮件正文/);
  assert.match(approvalHtml, /与本次邮件强相关的记忆/);
  assert.match(approvalHtml, /系统背景规则/);

  const calendarHtml = renderToStaticMarkup(React.createElement(CalendarPanel, {
    approvals: [],
    events: [],
    busy: false,
    onPropose: async () => {},
    onDecide: async () => {},
  }));
  assert.match(calendarHtml, /新建日程申请/);
  assert.match(calendarHtml, /还没有已创建的日程/);

  const memoryHtml = renderToStaticMarkup(React.createElement(MemoryPanel, {
    memories: [{
      memory_id: "candidate-smoke",
      account_id: "account-mock",
      memory_type: "semantic",
      content: "候选偏好",
      source_type: "approval_feedback",
      source_id: "approval:smoke",
      confidence: 0.4,
      importance: 0.55,
      status: "candidate",
      version: 1,
      evidence_count: 1,
      structured_value: {},
    }],
    busy: false,
    onCreate: async () => {},
    onUpdate: async () => {},
    onDelete: async () => {},
  }));
  assert.match(memoryHtml, /确认并启用/);
  assert.match(memoryHtml, /尚未参与任何草稿或风险判断/);

  const traceHtml = renderToStaticMarkup(React.createElement(TracePanel, {
    runs: [{
      thread_id: "thread-smoke",
      email_id: "mail-smoke",
      status: "completed",
      classification: "DRAFT",
      risk_level: "medium",
      state: { thread_id: "thread-smoke", trace_events: [{ node: "parse_email", status: "completed" }] },
      created_at: "2026-09-22T00:00:00+00:00",
      updated_at: "2026-09-22T00:00:00+00:00",
    }],
    selectedRunId: "thread-smoke",
    selectedRun: {
      thread_id: "thread-smoke",
      email_id: "mail-smoke",
      status: "completed",
      classification: "DRAFT",
      risk_level: "medium",
      state: { thread_id: "thread-smoke", trace_events: [{ node: "parse_email", status: "completed" }] },
      created_at: "2026-09-22T00:00:00+00:00",
      updated_at: "2026-09-22T00:00:00+00:00",
    },
    onSelect: () => {},
  }));
  assert.match(traceHtml, /执行轨迹/);
  assert.match(traceHtml, /parse_email/);

  console.log("UI smoke: approval, calendar, memory, and trace components rendered successfully.");
} finally {
  await server.close();
}