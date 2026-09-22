# MemFlow Mail 开发日志

本日志记录项目的重要开发变更。所有时间均使用北京时间
（Asia/Shanghai，UTC+8），历史记录只追加，不覆盖。

## 2026-09-20 10:30:45 +08:00

### 当前阶段

- 阶段0：最小可运行骨架。

### 已完成

- 根据项目基线建立 `app/`、`tests/`、项目配置和使用文档。
- 实现 `MailAgentState`、四类邮件路由、确定性 `MockModel` 和模拟数据。
- 实现七个 LangGraph 节点以及 HITL 暂停、同线程恢复和模拟执行。
- 添加分类路由、HITL 暂停恢复和完整流程测试。
- 为核心代码添加简单中文注释。
- 将所有 Python 源码和测试文件的首行模块说明统一为中英双语。
- 建立本开发日志，并在 README 中加入维护约定。

### 验证

- `uv run pytest`：10 项测试全部通过（耗时 0.43 秒）。

## 2026-09-20 15:52:13 +08:00

### 当前阶段

- 阶段1：Windows 单机 MVP。

### 已完成

- 新增 `MailProvider` 领域接口和 `MockMailProvider`，模拟发送包含幂等键。
- 为中英文付款、合同、账号、转账等高风险关键词补充确定性分类规则。
- 新增 SQLite 业务仓库，持久化 Agent 运行、审批任务和记忆。
- 使用 LangGraph `SqliteSaver` 保存检查点，支持应用服务重建后恢复 HITL。
- 用户编辑草稿或提交反馈后写入低置信度候选偏好记忆。
- 新增 Streamlit 模拟收件箱、邮件详情、审批中心、记忆和执行轨迹页面。
- 新增 `.env.example`、日志脱敏工具和阶段1运行文档。
- 测试扩展到 Provider、持久化、跨重启恢复、候选记忆、拒绝路径和脱敏。

### 验证

- `uv run pytest`：23 项测试全部通过（最终回归耗时 1.93 秒）。
- Streamlit 无头模式启动成功，页面脚本渲染测试通过。
- `uv run python -m app.demo`：阶段0兼容演示仍可运行。

## 2026-09-20 16:01:10 +08:00

### 修复

- 修复通过 `uv run streamlit run app/streamlit_app.py` 启动时无法导入 `app` 的问题。
- 增加 Hatchling 构建配置，使 `uv sync` 自动安装本地 `memflow-mail` 包。
- 新增包导入回归测试，防止相同问题再次出现。

### 验证

- `uv sync` 成功构建并安装 `memflow-mail==0.2.0`。
- 隔离导入验证成功，`app` 来自当前项目目录。
- Streamlit 使用原启动方式成功监听本地端口。
- `uv run pytest`：24 项测试全部通过（耗时 1.82 秒）。

## 2026-09-20 16:06:05 +08:00

### 修复

- 修复点击“查看并处理”时触发 `StreamlitWidgetAlreadyInstantiatedError` 的问题。
- 将导航状态修改移入按钮 `on_click` 回调，确保在侧边栏组件重新创建前切换页面。
- 新增收件箱按钮跳转到邮件详情的回归测试。

### 验证

- Streamlit 点击跳转测试通过，未出现页面异常。
- `uv run pytest`：25 项测试全部通过（耗时 1.98 秒）。

## 2026-09-20 17:08:40 +08:00

### Git 管理

- 准备使用 `main` 分支初始化本地 Git 仓库并创建阶段1首个提交。
- `.env`、SQLite 数据库、虚拟环境和运行缓存继续由 `.gitignore` 排除。
- GitHub CLI 的现有登录令牌已失效，远程仓库创建与推送需重新登录后继续。

## 2026-09-20 17:36:54 +08:00

### GitHub 发布

- GitHub CLI 已重新授权账号 `Alanhzg`。
- 创建私有仓库 `Alanhzg/MemFlow-Mail`，并设置为本地 `origin`。
- 确认 biuuu/mihomo 的本地混合代理为 `127.0.0.1:9674`。
- 为 Git 持久化仅针对 `https://github.com` 的全局代理配置。
- 首次推送成功，本地 `main` 已跟踪远程 `origin/main`。

## 2026-09-20 18:05:59 +08:00

### 阶段1技术栈升级

- 在 `feature/fastapi-backend` 分支将交互层由 Streamlit 替换为 FastAPI。
- 新增邮件、运行、审批、记忆和健康检查 REST API，以及 OpenAPI 文档。
- 使用 FastAPI lifespan 管理 `MailWorkflowService` 和 SQLite 连接。
- 选择 React 19 + TypeScript + Vite 作为前端技术栈，实现五个工作台视图。
- Vite 开发模式代理 `/api`；生产构建由 FastAPI 同源托管。
- 移除 Streamlit 代码和依赖，保留 LangGraph、SQLite、HITL 和 Mock Provider。
- 新增 FastAPI 集成测试，并更新 Windows 安装、开发和构建文档。

### 验证

- `uv run pytest`：27 项测试全部通过（耗时 2.20 秒）。
- `npm.cmd run build`：TypeScript 检查和 Vite 生产构建通过。
- npm 审计：0 个已知漏洞。
- FastAPI `/api/health` 返回 200，根地址成功提供 React 页面。

## 2026-09-21 09:55:28 +08:00

### 阶段2单 QQ 邮箱接入

- 按开发路线阶段2启动真实邮箱接入，当前范围限定为一个 QQ/foxmail 账户。
- 新增统一 MailProvider 方法以及 QQ IMAP/SMTP SSL Provider。
- 按 UID 增量读取未读邮件，并结合账户、UID 和 Message-ID 去重。
- 支持中文主题和正文、HTML 纯文本化、线程头以及附件元数据解析。
- 回复邮件保留 In-Reply-To 和 References，且 SMTP 发送仍只能由 HITL 批准触发。
- 新增 QQ 账户绑定、无发送连接测试、同步、状态查询和解绑 API。
- 授权码使用 Fernet 加密入库，密钥独立保存在 Git 忽略的数据目录。
- 新增 React 邮箱连接页、同步状态、脱敏邮箱展示和解绑操作。
- 新增解析、加密、去重、认证失败、审批前不发送和线程回复测试。
- 更新 Windows 使用说明和 QQ 邮箱官方帮助入口。

### 验证

- `uv run pytest --basetemp data/pytest-20260921-stage2-final2 -p no:cacheprovider`：
  35 项测试全部通过（2.62 秒）。
- `npm.cmd run build`：TypeScript 检查和 Vite 生产构建通过。
- 尚未使用用户真实 QQ 授权码，因此真实服务器连接、收信和发信验收待本机联调。

## 2026-09-21 10:36:07 +08:00

### 阶段2体验修复与可选 DeepSeek

- 定位审批中心的高风险任务为阶段1遗留的 mock-004 付款模拟邮件。
- 审批列表改为按当前邮箱账户隔离，QQ 模式不再混入历史 Mock 审批。
- 高风险审批增加邮件主题，并使用“确认已处理”等更准确的按钮文案。
- 移除 Mock 草稿末尾“已应用偏好”的括号备注，旧任务也在界面隐藏该备注。
- 新增可选 DeepSeek 草稿模型；API Key 只从本机 .env 读取。
- DeepSeek 结合发件人、主题、正文和可见记忆生成草稿，安全分类仍使用确定性规则。
- 刷新数据按钮增加禁用态、“正在刷新”和带时间的成功反馈。
- 账户页面和侧边栏显示当前使用 DeepSeek 或 MockModel。

### 验证

- `uv run pytest --basetemp data/pytest-20260921-deepseek-final -p no:cacheprovider`：
  39 项测试全部通过（3.07 秒）。
- `npm.cmd run build`：TypeScript 检查和 Vite 生产构建通过。
- DeepSeek 使用模拟 HTTP 响应完成离线测试；真实 Key 联调由用户在本机配置。

## 2026-09-21 11:31:59 +08:00

### 阶段3分层长期记忆

- 从已推送的阶段2提交 `3b98e68` 创建独立分支
  `feature/stage3-memory`，保留可随时回退的阶段2版本。
- 在现有 SQLite `memories` 表上执行非破坏式增量迁移，增加结构化值、
  指纹、重要度、有效期、版本号和证据次数字段。
- 实现会话、语义、情景和程序四类记忆，并增加 SQLite FTS5 全文索引。
- 检索同时考虑用户、邮箱账户、联系人、文本匹配、置信度、重要度和记忆类型。
- HITL 审批后写入情景记忆；草稿修改或反馈写入候选语义记忆。
- 相同反馈重复出现时累积来源、版本和证据次数，并逐步提高置信度。
- 新增记忆创建、编辑、启停和软删除 REST API；软删除数据保留审计记录但
  不再参与检索。
- React 记忆页支持管理明确偏好和规则；审批页展示草稿使用的记忆、来源和
  匹配分。
- 保持单 QQ 邮箱、DeepSeek 本机配置和人工审批安全边界，不引入
  PostgreSQL、向量数据库、Celery、Kafka 或 Docker。

### 验证

- `uv run pytest --basetemp data/pytest-20260921-stage3-final -p no:cacheprovider`：
  45 项测试全部通过（4.11 秒）。
- `npm.cmd run build`：TypeScript 检查和 Vite 生产构建通过。
- 阶段3专项测试覆盖四类记忆、联系人历史召回、重复反馈增信、记忆删除、
  审批来源展示和 REST CRUD。

## 2026-09-21 15:03:15 +08:00

### DeepSeek 空草稿修复与全局使用说明

- 确认当前 DeepSeek Key、网络和 `deepseek-flash` 合成请求可正常生成草稿，
  截图错误来自模型偶发返回空 `content`，不是 LangGraph 或 QQ 邮箱故障。
- DeepSeek 空正文现在自动重试一次；连续为空时使用本地安全模板继续审批，
  并在页面明确提示回退，不再中断整个工作流。
- 保留认证、余额、网络和响应结构等真实错误，避免静默掩盖配置问题。
- 邮箱连接、收件箱、邮件详情、审批中心、记忆和执行轨迹均增加可收起的
  页面用途、三步操作和安全边界说明。
- 邮件详情按钮改为“开始分析并生成草稿”，并明确说明启动处理不会直接发送。
- 记忆页面改用“回复偏好、历史案例、处理规则”等用户语言；增加示例、
  范围解释、中文状态和来源，技术指标默认折叠。
- 记忆内容默认只读，点击“修改内容”后才进入编辑状态；删除前增加确认。
- 审批页明确标注真实发送行为，并将反馈输入解释为系统学习内容。

### 验证

- DeepSeek 使用不含真实邮件的合成请求联调成功，草稿长度正常。
- `uv run pytest --basetemp data/pytest-20260921-ux-fix-final -p no:cacheprovider`：
  47 项测试全部通过（4.19 秒）。
- `npm.cmd run build`：TypeScript 检查和 Vite 生产构建通过。

## 2026-09-21 15:27:03 +08:00

### 高风险邮件人工回复

- 高风险 `ESCALATE` 审批任务增加人工回复正文输入框。
- 高风险邮件仍不生成自动草稿，也不会因为进入审批中心而自动发送。
- 用户可以选择“发送我写的回复”“不发送，仅标记已处理”或“暂不处理”。
- 只有正文非空且用户明确点击发送时，后端才允许 MailProvider 发送。
- 执行轨迹增加 `manual_high_risk_reply` 和 `no_send` 模式，便于审计。
- 审批中心使用说明同步解释三种处理方式和安全边界。

### 验证

- `uv run pytest --basetemp data/pytest-20260921-manual-risk-reply -p no:cacheprovider`：
  49 项测试全部通过（4.27 秒）。
- `npm.cmd run build`：TypeScript 检查和 Vite 生产构建通过。
- 测试覆盖手写回复后发送，以及无回复正文时只标记处理、不发送两条路径。

## 2026-09-21 15:36:58 +08:00

### 收件箱长邮件卡片优化

- 收件箱卡片改为统一高度，避免单封长邮件把同一行其他卡片全部撑高。
- 邮件正文超出可视区域时在卡片内部滚动，并使用窄滚动条。
- 邮件主题最多展示两行，过长内容自动截断。
- “查看并处理”按钮固定在卡片底部，所有卡片的操作位置保持一致。
- 卡片最小宽度从 280px 调整为 320px，减少宽屏下过多的狭窄列。
- 移动端使用单列布局和较紧凑的卡片高度。

### 验证

- `npm.cmd run build`：TypeScript 检查和 Vite 生产构建通过。

## 2026-09-22 09:20:21 +08:00

### 阶段4A日程建议与安全审批

- 从阶段3稳定提交 `11be1a2` 创建独立分支
  `feature/stage4-calendar-product`，阶段3版本可随时回退。
- 新增统一 `CalendarProvider` 协议和可重复的 `MockCalendarProvider`，
  覆盖日程查询、空闲时段查询、创建、修改和删除。
- LangGraph 新增日程建议节点，可从含明确日期和时间的中英文邮件中提取标题、
  开始时间、结束时间和时区；没有明确时间时不会猜测创建。
- 新增独立的日程 HITL 任务和 SQLite 日程持久化；创建、修改、删除均只提交
  申请，批准后才调用 Provider，拒绝时不改变日历。
- 新增日程事件、空闲时段、待审批任务、操作申请和审批决定 REST API。
- React 增加“日程”工作台，可修改邮件建议、手动提交创建申请、查看日程，
  并对修改或删除操作进行二次审批。
- Windows 增加 `tzdata` 依赖，确保 `Asia/Shanghai` 时区解析可重复。
- 当前阶段使用本地 MockCalendar，不连接真实飞书、钉钉、企业微信、
  Google 或 Outlook 日历，也未扩展多邮箱和登录注册。

### 验证

- `uv run pytest --basetemp data/pytest-20260922-stage4-final -p no:cacheprovider`：
  58 项测试全部通过（6.60 秒），仅有 1 条 Starlette 上游弃用警告。
- `npm.cmd run build`：TypeScript 检查和 Vite 生产构建通过。
- 覆盖邮件时间提取、无时间不猜测、Provider CRUD、空闲时段、所有写操作
  必须审批、审批拒绝、重启恢复和邮件建议转审批任务。

## 2026-09-22 09:49:01 +08:00

### DeepSeek 首次草稿空内容修复

- 确认空草稿不是 API Key、网络或应用启动失败，而是 `deepseek-flash`
  默认思考模式偶发只消耗推理 token、未返回最终 `content`。
- 邮件草稿请求明确设置 `thinking.type=disabled`，让模型直接生成最终正文。
- 保留空内容自动重试和本地安全模板回退，继续保护异常情况下的可用性。
- 新增请求参数回归测试，防止后续修改意外重新启用思考模式。

### 验证

- 不含真实邮件的 DeepSeek 合成请求返回 `provider=deepseek`、
  `warning=None`，正文长度 66。
- DeepSeek 与 API 专项测试：11 项全部通过。
- 完整回归：58 项全部通过（5.12 秒），仅有 1 条 Starlette 上游弃用警告。

## 2026-09-22 10:02:49 +08:00

### 可点击月历视图

- 日程页面新增按月展示的七列日历，支持上个月、今天和下个月切换。
- 有会议或其他安排的日期显示标题标记；同一天超过两项时显示剩余数量。
- 每个日期均可点击，月历下方展示当天日程的时间、标题和备注。
- 当前日期和已选择日期使用不同视觉状态，移动端将标题标记收缩为圆点。
- 原有的日程创建、修改、删除和独立 HITL 审批流程保持不变。

### 验证

- `npm.cmd run build`：TypeScript 检查和 Vite 生产构建通过。
- 当前环境没有可用的浏览器控制实例，未执行自动截图点击验收。
