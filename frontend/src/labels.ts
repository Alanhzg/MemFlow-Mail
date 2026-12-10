const classificationLabels: Record<string, string> = {
  IGNORE: "忽略",
  NOTIFY: "仅通知",
  DRAFT: "建议回复",
  ESCALATE: "人工处理",
};

const riskLabels: Record<string, string> = {
  low: "低风险",
  medium: "中风险",
  high: "高风险",
};

const priorityLabels: Record<string, string> = {
  low: "低优先级",
  normal: "普通优先级",
  high: "高优先级",
  urgent: "紧急",
};

const statusLabels: Record<string, string> = {
  connected: "已连接",
  idle: "尚未同步",
  success: "成功",
  error: "失败",
  pending: "待处理",
  pending_approval: "等待审批",
  completed: "已完成",
  approve: "批准",
  reject: "拒绝",
  approved: "已批准",
  rejected: "已拒绝",
  sent: "已发送",
  skipped: "未发送",
  created: "已创建",
  updated: "已更新",
  deleted: "已删除",
};

const reasonLabels: Record<string, string> = {
  SEND_EXTERNAL_MESSAGE: "将向外部联系人发送邮件",
  HIGH_RISK_CONTENT: "邮件包含高风险内容",
  SENSITIVE_ACTION_REQUIRES_REVIEW: "敏感操作必须人工确认",
};

const nodeLabels: Record<string, string> = {
  parse_email: "解析邮件",
  triage_email: "判断处理方式",
  extract_tasks: "提取待办与截止时间",
  plan_actions: "制定处理计划",
  revise_plan: "修订处理计划",
  assess_priority: "评估邮件优先级",
  retrieve_memory: "查找相关记忆",
  retrieve_documents: "查找本地资料",
  apply_memory_rules: "应用安全规则",
  suggest_calendar: "识别日程建议",
  draft_reply: "生成回复草稿",
  review_action: "记录人工决定",
  execute_mock_action: "执行最终操作",
  update_memory: "更新运行记录",
};

function translated(map: Record<string, string>, value?: string | null, fallback = "—") {
  if (!value) return fallback;
  return map[value] ?? value;
}

export const classificationLabel = (value?: string | null) => translated(classificationLabels, value);
export const riskLabel = (value?: string | null) => translated(riskLabels, value);
export const priorityLabel = (value?: string | null) => translated(priorityLabels, value);
export const statusLabel = (value?: string | null) => translated(statusLabels, value);
export const reasonLabel = (value?: string | null) => translated(reasonLabels, value);
export const nodeLabel = (value?: string | null) => translated(nodeLabels, value);
