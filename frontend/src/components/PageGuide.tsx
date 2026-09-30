import type { Page } from "../types";

const pageGuides: Record<Page, { purpose: string; steps: string[]; note: string }> = {
  account: {
    purpose: "连接你的 QQ 邮箱，并把未读邮件同步到本机数据库。",
    steps: ["填写 QQ 邮箱和客户端授权码", "验证绑定", "点击“同步未读邮件”"],
    note: "授权码不是 QQ 登录密码；同步和连接测试都不会发送邮件。",
  },
  inbox: {
    purpose: "查看已经同步到本机的邮件，并选择一封交给智能体处理。",
    steps: ["按主题或发件人搜索", "需要时点击“加载更多”", "选择邮件并确认正文后启动处理"],
    note: "这里只是选择邮件，不会自动回复或发送。",
  },
  detail: {
    purpose: "让 LangGraph 分类邮件、提取明确待办、检索相关记忆，并在需要时生成回复草稿。",
    steps: ["确认选中的邮件", "点击“开始分析并生成草稿”", "在审批中心核对优先级、待办、截止时间和草稿"],
    note: "启动处理不会直接发送邮件；只有你在审批中心批准后才可能发送。",
  },
  approvals: {
    purpose: "在任何真实发送前，由你检查、修改并最终决定是否发送。",
    steps: ["普通邮件检查模型草稿；高风险邮件由你手写回复", "按需要填写反馈", "选择发送、仅标记已处理或暂不处理"],
    note: "高风险邮件绝不会自动发送；只有你亲自填写正文并点击“发送我写的回复”才会发送。",
  },
  calendar: {
    purpose: "用月历查看每天的会议和安排，并处理邮件识别出的日程建议。",
    steps: ["在月历中同时查看已批准与待审批项目", "点击红色冲突日期检查重叠时间", "确认无冲突后再批准写入日历"],
    note: "查询日程可以直接执行；创建、修改和删除始终需要你明确批准。",
  },
  memories: {
    purpose: "告诉系统你的长期偏好和处理规则，也可以管理系统从反馈中学到的内容。",
    steps: ["新增“回复偏好”或“处理规则”", "选择只用于当前邮箱还是全部邮箱", "定期检查、修改或停用"],
    note: "“待观察”不会参与草稿或风险判断，需要你明确确认后才会启用。",
  },
  trace: {
    purpose: "查看一次处理经过了哪些节点，以及最终分类、风险和执行结果。",
    steps: ["按邮件主题选择运行", "查看路由原因、记忆和最终结果", "需要排查时展开完整结构化状态"],
    note: "这里展示程序状态和结果，不展示模型的隐藏思维过程。",
  },
};

export default function PageGuide({ page }: { page: Page }) {
  const guide = pageGuides[page];
  return <section className="page-guide" aria-label="当前页面使用说明">
    <div><span className="guide-icon">?</span><div><strong>这个页面做什么？</strong><p>{guide.purpose}</p></div></div>
    <ol>{guide.steps.map((step) => <li key={step}>{step}</li>)}</ol>
    <p className="guide-note">{guide.note}</p>
  </section>;
}
