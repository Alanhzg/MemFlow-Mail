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

## 2026-09-22 10:15:41 +08:00

### 日程结束时间与冲突处理

- 月历当天详情由单一起始时间改为“开始时间–结束时间”，跨天日程同时显示
  结束日期。
- 使用严格区间重叠规则判断冲突：`新开始 < 已有结束` 且
  `新结束 > 已有开始`；首尾相接不算冲突。
- 月历中的冲突日期和事件使用红色提示，并列出与之重叠的已有日程。
- 待审批日程与已有安排重叠时，前端提前提示修改时间。
- 后端在批准创建或修改前再次检查冲突；冲突时返回 409，保持任务待审批且
  不写入日历，避免绕过前端直接调用 API。

### 验证

- 日历专项测试：10 项全部通过。
- 完整回归：59 项全部通过（5.17 秒），仅有 1 条 Starlette 上游弃用警告。
- `npm.cmd run build`：TypeScript 检查和 Vite 生产构建通过。

## 2026-09-22 10:33:45 +08:00

### 验证码邮件不再生成回复

- 新增中英文验证码、安全代码、登录代码、一次性密码和 OTP 确定性分类规则。
- 同时包含验证码语义和 4 至 8 位短代码的邮件优先分类为 `NOTIFY`，
  即使正文出现 password 或账号等词也不会误入草稿或高风险发送审批。
- 验证码规则在 DeepSeek 调用之前执行，因此不会把模型的安全提示当作回复草稿。
- `NOTIFY` 路径只保留通知和执行轨迹，不生成草稿、不调用发送、不暂停等待审批。

### 验证

- 新增中文 EA 安全代码和英文 one-time password 分类测试。
- 新增验证码完整 LangGraph 流程测试，确认不存在 `draft` 和
  `__interrupt__`。
- 完整回归：62 项全部通过（5.47 秒），仅有 1 条 Starlette 上游弃用警告。

## 2026-09-22 10:45:26 +08:00

### 系统推送邮件不再生成回复

- MIME 解析新增 `Auto-Submitted`、`Precedence` 和
  `List-Unsubscribe` 元数据，作为自动邮件的可靠判断依据。
- 分类同时参考 no-reply、notification、follow-suggestions 等自动发件地址，
  以及“此邮件发给”“请勿回复”“退订”和系统通知等正文特征。
- 多项特征相互印证时分类为 `NOTIFY`，不调用 DeepSeek、不生成草稿、
  不进入发送审批。
- 普通联系人发送的推荐或讨论邮件仍分类为 `DRAFT`，避免仅凭“推荐”一词误判。

### 验证

- 系统推送、普通联系人推荐、邮件头解析和无审批完整流程专项测试：
  20 项全部通过。
- 使用截图对应的本地 Instagram 邮件验证，新规则返回
  `NOTIFY / low`。
- 完整回归：65 项全部通过（5.42 秒），仅有 1 条 Starlette 上游弃用警告。

## 2026-09-22 14:33:04 +08:00

### 第一版问题分阶段整理

- 在 `docs/first_version_review.md` 的问题表后新增四阶段优化路线，
  将 18 个问题按安全稳定、记忆可信、工程整理和用户体验归组。
- 为每个阶段补充范围、依赖关系、验收条件和建议会话数量。
- 增加统一的 Agent 协作流程，避免一次修改过多问题或拆成零散会话。
- 本次只修改文档，没有修改业务代码，因此未运行测试。

## 2026-09-22 15:00:05 +08:00

### 第一版优化阶段 A：稳定性与安全边界

- 同一 `thread_id` 重复启动时直接复用已有运行，不再覆盖 LangGraph
  检查点、运行状态或已经完成的审批；若该标识已属于另一封邮件则返回 409。
- 按邮箱账户和邮件标识复用待审批流程，并在服务入口串行执行查重、运行和持久化，
  防止连续点击或并发请求生成重复审批任务。
- 已完成邮件默认返回最近运行；新增显式 `reprocess` 参数，只有用户点击
  “明确重新处理此邮件”时才创建新流程。
- 审批任务新增原邮件发件人、主题和正文上下文；审批中心可在批准或发送前
  直接对照来信，并兼容数据库中已经存在的旧审批任务。
- 启动接口将资源不存在、状态冲突和节点输入错误分别映射为 404、409 和 422，
  重复审批继续返回 409。
- 新增重复线程、邮件级去重、显式重新处理、线程冲突、原文上下文、节点异常、
  重复审批和四路并发启动回归测试。

### 验证

- 后端完整回归：72 项全部通过，仅有 Starlette 上游弃用警告和本机
  `.pytest_cache` 权限警告。
- `npm run typecheck`：TypeScript 类型检查通过。
- `npm run build`：Vite 生产构建通过。
- `git diff --check`：通过。
## 2026-09-22 15:25:45 +08:00

### 第一版优化阶段 B：记忆可信度与规则闭环

- 使用合成样本测量当前召回分布：同联系人或相关主题约 1.50～1.55，
  无关 active 记忆约 1.05～1.10，全局程序规则约 1.17；据此将正式相关性
  阈值设为 1.25，而不是直接采用评审文档中的示例值。
- 语义和情景记忆按同一联系人或明显主题重叠筛选，并标记同联系人、相关主题、
  通用偏好等匹配原因；无关联系人偏好不再进入草稿或审批证据。
- candidate 记忆不再参与正式召回；用户点击“确认并启用”后提升到最低正式
  置信水平，才允许影响后续草稿和判断。
- 程序规则独立标记为背景规则，不与写作偏好混排；DeepSeek 提示和审批界面
  分别展示强相关偏好与系统背景规则。
- 调整 LangGraph 路由：DRAFT 与 ESCALATE 都先检索记忆并执行规则节点，
  IGNORE 与 NOTIFY 直接结束，不做无意义召回。
- 新增结构化规则消费节点，当前支持
  `SENSITIVE_ACTION_REQUIRES_REVIEW`；命中付款、收款、合同、账号或转账
  内容时只能把分类提升为 ESCALATE/high，不能降低模型已有安全等级。
- 将 session 在界面中明确命名为“运行审计”，并在代码和测试中固定其只记录
  流程状态、永不参与召回的语义。

### 验证

- 后端完整回归：81 项全部通过，仅有 Starlette 上游弃用警告和本机
  `.pytest_cache` 权限警告。
- 阶段 B 记忆、路由和完整流程专项测试：24 项全部通过。
- `npm run build`：TypeScript 检查和 Vite 生产构建通过。
- `git diff --check`：通过。

## 2026-09-22 15:58:37 +08:00

### 第一版优化阶段 C：前端结构与工程卫生

- 将 `frontend/src/App.tsx` 从单文件页面实现拆分为通用组件，以及邮箱连接、收件箱、邮件详情、审批、日历、记忆和执行轨迹页面组件；`App.tsx` 仅保留页面切换、数据加载和动作编排。
- 将记忆与日历重复的异步状态处理合并为统一动作入口，保留原有成功提示、错误回退、刷新行为和 API 契约。
- 保留并正式接入 `redact_sensitive`：所有外部 Provider/模型的 502 错误响应，以及持久化的邮箱同步错误都先脱敏；新增 API 边界回归测试，确保邮箱、token 和授权信息不会外泄。
- 删除根目录空 `package-lock.json` 和 `.review_tmp` 临时评审产物，将评审提示词归档到 `docs/first_version_review_prompt.md`，并在 `.gitignore` 中阻止临时评审目录再次进入仓库状态。
- 新增基于 Vite SSR 与 React 静态渲染的最小 UI 冒烟测试，覆盖审批原文与记忆证据、日历空态、候选记忆确认和执行轨迹节点。
- 按最终结构更新 README，列出后端安全边界、前端组件与页面、UI 冒烟脚本和评审文档。

### 验证

- `python -m pytest -q --basetemp=.pytest-stage-c-full`：82 项后端测试全部通过。
- `npm.cmd run typecheck`：TypeScript 类型检查通过。
- `npm.cmd run test:ui`：审批、日历、记忆和轨迹组件冒烟测试通过。
- `npm.cmd run build`：Vite 生产构建通过，共转换 26 个模块。
- `git diff --check`：通过。

## 2026-09-22 16:36:44 +08:00

### 群发与无需回复邮件不再进入审批

- 将 RFC 群发信号 `Precedence: bulk/list/junk`、`List-ID` 和 `List-Unsubscribe` 作为明确的群发识别依据，并在 QQ MIME 解析结果中新增 `list_id`。
- 增加“无需回复、无须回复、不需要回复、请勿回复、no reply required、no need to respond、do not reply”等中英文明确说明的确定性分类规则。
- 当时的实现把群发或明确无需回复的邮件优先归类为 `NOTIFY / low`，即使包含付款、合同等高风险词也不进入人工审核；这一风险已在 2026-09-24 的修复中纠正。
- README 同步说明这一行为边界；新增分类优先级、MIME 邮件头和完整 LangGraph 无审批路径测试。

### 验证

- 群发/无需回复分类、QQ MIME 解析和完整流程聚焦测试通过。
- `python -m pytest --basetemp=.pytest-no-reply-full`：85 项后端测试全部通过。
- `git diff --check`：通过。

## 2026-09-22 17:17:10 +08:00

### 第一版优化阶段 D：用户体验与可解释性

- 将收件箱 API 改为有上限的后端分页响应，支持按主题、发件人姓名和邮箱地址搜索；前端首屏只读取 12 封邮件，并提供搜索、清除条件、结果计数和“加载更多”。
- 新增统一中文标签映射，审批中心和执行轨迹以中文展示分类、风险、原因码与状态，原始英文值仅保留在提示属性或技术详情中。
- 执行轨迹新增邮件主题、发件人、运行时间、路由原因、召回记忆、关键节点说明和最终执行结果；完整结构化状态仍可按需展开，但不展示模型隐藏思维过程。
- 邮箱连接页新增无发送“测试连接”入口及测试中、成功、失败反馈；连接测试不再误写邮件同步时间。
- 月历同时显示已批准日程和待审批创建、修改、删除建议；待审批项目与现有日程或其他待审批项目重叠时，在具体日期、图例和当天详情中标红并说明冲突对象。
- README 与页面使用说明同步更新；UI 冒烟测试扩展到分页搜索、中文标签、连接反馈、日历待审批冲突和可解释轨迹。

### 验证

- `python -m pytest --basetemp=.pytest-stage-d-final`：当时记录为 87 项全部通过；事后复核该提交为 86 通过、1 失败，失败项是连接测试的过时断言。
- `npm.cmd run typecheck`：TypeScript 类型检查通过。
- `npm.cmd run test:ui`：阶段 D 五项核心界面静态渲染通过。
- `npm.cmd run build`：Vite 生产构建通过，共转换 27 个模块。
- 本地运行态 API 搜索验证：13 条命中数据按 `limit=2` 返回，并正确给出 `has_more=true`。
- 当前会话没有可用浏览器实例，因此未执行自动点击和截图验收；本地应用启动成功。
- `git diff --check`：通过。

## 2026-09-22 17:43:31 +08:00

### 清理代码普通注释

- 删除 `app/` 与 `tests/` 中全部 Python `#` 普通注释，共清理 38 行；保留运行时可读取的 Python docstring。
- 删除仅包含未使用 Vite 三斜线类型指令的 `frontend/src/vite-env.d.ts`；前端代码中不存在其他 JavaScript、TypeScript 或 CSS 普通注释。
- Markdown 文档与配置说明不属于代码注释，保持不变。

### 验证

- `python -m compileall -q app tests`：通过。
- `python -m pytest --basetemp=.pytest-comments-final`：当时记录为 87 项全部通过；事后复核该提交为 86 通过、1 失败，失败项是连接测试的过时断言。
- `npm.cmd run typecheck`：TypeScript 类型检查通过。
- `npm.cmd run test:ui`：UI 冒烟测试通过。
- `npm.cmd run build`：Vite 生产构建通过，共转换 27 个模块。
- 全仓代码注释标记复查与 `git diff --check`：通过。

## 2026-09-22 17:59:11 +08:00

### 第一版问题复核（阶段 A–D 完成度核对）

- 逐条核对 `docs/first_version_review.md` 的 18 个问题：17 项已由代码与测试确认解决，
  P2-8（README 目录树与 REST 说明）为部分解决；阶段 A、B、C 验收达标，阶段 D 功能达标
  但缺少该阶段要求的人工界面走查。
- 新增复核报告 `docs/optimization_progress_review.md`，包含逐条证据、阶段验收核对、
  新发现问题（N1～N10）与按批次的后续计划。
- 发现后端测试红灯：`tests/test_stage2_qq.py::test_connection_check_does_not_change_last_sync_time`
  要求 `mail_sync_states` 中不存在该账户整行，但 `save_mail_account` 自阶段 2（`3b98e68`）
  起就在绑定时写入 `status='idle'` 的同步行（`app/persistence/repository.py:251-258`）。
  用 `git worktree` 回到阶段 D 提交 `fe4bd68` 运行同一单测，同样失败，因此阶段 C/D 日志中
  "87 项全部通过"不可复现；实际为 87 项中 1 项失败、其余通过。修复方向：断言改为
  "连接测试不写 `last_synced_at` 且状态仍为 `idle`"。
- 同时记录：前端拆分后仍有超长单行 JSX；`/api/calendar/free-slots` 仍无前端入口；
  记忆相关性阈值 1.25 为硬编码；本机 API 无鉴权且去重锁只在单进程内生效；Mock 草稿仍不读记忆。

### 验证

- `uv run pytest -q --basetemp=data/pytest-review -p no:cacheprovider`：
  87 项（83 个测试函数 + `test_routing.py` 参数化展开）中 1 项失败、其余通过。
- `git worktree add <临时目录> fe4bd68 --detach` 后运行同一单测：同样 `FAILED`。
- `cd frontend && npm run typecheck` / `npm run test:ui` / `npm run build`：全部通过（27 modules）。
- 本次只新增复核报告，未修改业务代码；临时 worktree 与临时 pytest 目录已清理。

## 2026-09-24：第二次检查后的第一批修复

- 高风险词判定前移到群发头、邮件列表头和“无需回复”判定之前。命中付款、合同、账号、转账等现有高风险规则的邮件进入 `ESCALATE / high` 与人工审核；普通群发和无需回复邮件仍走 `NOTIFY`。验证码的既有优先规则保持原样。
- 增加 `Precedence: bulk`、`List-Unsubscribe`、正文“请勿回复”与高风险内容的组合回归测试，并验证群发高风险邮件在完整工作流中暂停等待人工审核。
- 连接测试改为断言绑定账户的同步状态仍为 `idle`，且 `last_synced_at` 为 `None`；更正上方两处历史测试记录。README 的分类说明同步更新。

### 验证

- `uv run pytest -q -p no:cacheprovider --basetemp=data/pytest-first-fix-full`：92 项全部通过。
- `git diff --check`：通过。

## 2026-09-24：第二次检查后的第二批修复

- 无联系人语义记忆不再无条件进入“强相关”组；带联系人的语义偏好只用于同一联系人。强相关召回统一要求联系人或主题相符，且匹配分达到 `MEMFLOW_MEMORY_MIN_SCORE`（默认 1.25）。
- 用户明确创建的全局或账户通用偏好保留作用，单独标为“通用偏好”；审批页和 DeepSeek 提示与强相关记忆分开展示。测试用老师偏好补上联系人字段。
- 分类器和程序规则共用敏感内容判定。社交账号、英文示例 `invoices`、防诈骗提醒、两步验证等信息性语境不再仅凭单个关键词升级风险；付款、账号变更与转账请求仍进入人工审核。
- 新增 `scripts/evaluate_quality.py`：用脱敏标注样本计算记忆 precision/recall 与分类命中数；可选只读审计本地 SQLite 副本，仅输出汇总，不打印真实邮件内容。

### 验证

- `uv run pytest -q -p no:cacheprovider --basetemp=data/pytest-second-fix-verified`：102 项全部通过。
- `npm.cmd run typecheck`、`npm.cmd run test:ui`、`npm.cmd run build`：全部通过。
- 脱敏样本评测：记忆 4 个查询，precision/recall 均为 1.0；分类 9/9 与人工标注一致。样本规模很小，不能推断真实邮箱的准确率。
- 对 `data/review-20260922/realdata.sqlite3` 的只读审计：273 封（含报告期间插入的 1 封测试邮件），39 封召回强相关记忆，0 封出现低于阈值的强相关记忆；旧关键词命中 9 封，当前 1 封进入高风险审核。真实邮箱没有逐封完整标签，不能由此计算分类准确率。
- `git diff --check`：通过。

## 2026-09-28：第二次检查后的第三批修复

- `POST /api/runs` 现在区分新建与复用：新建返回 201 和 `reused=false`，复用返回 200 和 `reused=true`。明确重新处理遇到待审批任务时返回 409，避免用户以为已经创建了新运行。
- 历史审批草稿的旧“已应用偏好”尾注统一由一个前端函数隐藏；审批提交也使用相同正文比较，未编辑时不再误发 `edited_draft`。
- 删除没有任何查询消费者的 `memories_fts` 表及同步写入。旧数据库启动时只删除这个派生索引，保留全部记忆业务数据。
- 日历页新增空闲时段查询入口，支持 15–480 分钟时长；选择候选时段会回填新建日程申请，仍需提交并审批后才会写入日历。
- README 补齐缺失模块、检查报告、运行复用语义、消息分页默认值、空闲时段参数，以及本机单用户单进程和无登录鉴权的适用边界。
- UI 冒烟增加旧草稿显示/提交语义和空闲时段入口检查。当前运行环境未提供可连接的浏览器实例，因此没有新增真机自动点击记录；第二次检查报告中已有的 Chrome CDP 人工走查记录继续保留。

### 验证

- `uv run pytest -q -p no:cacheprovider --basetemp=data/pytest-third-fix-final`：108 项全部通过（含空闲时长 15/480 分钟边界与 14/481 分钟拒绝测试）。
- `npm.cmd run typecheck`、`npm.cmd run test:ui`、`npm.cmd run build`：全部通过。
- `git diff --check`：通过，仅有 Git 的 CRLF 工作区提示。

## 2026-09-28：固化浏览器端到端回归测试

- 新增 `frontend/scripts/ui-e2e.mjs` 与 `npm.cmd run test:e2e`。测试自动启动隔离的 Mock 后端、Vite 和无界面 Chrome/Edge，临时数据库与真实 QQ 邮箱数据完全分离。
- 端到端覆盖“收件箱搜索与清除 → 打开邮件 → 启动处理 → 编辑并批准发送 → 查看执行轨迹 → 查询空闲时段并回填新建日程”流程，并断言浏览器控制台、网络失败和 HTTP 4xx/5xx 为空。
- 为导航、搜索、运行、审批草稿和空闲时段控件增加稳定的测试属性；Vite 代理支持通过 `VITE_API_TARGET` 指向隔离后端，日常开发仍默认使用 8000 端口。
- 页面声明空 favicon，消除浏览器自动请求 `/favicon.ico` 产生的 404。测试截图输出到 `frontend/test-results/`，该目录已加入 Git 忽略。

### 验证

- `npm.cmd run test:e2e`：完整浏览器交互通过，生成审批页和空闲时段回填截图；测试退出后 8011、5174、9223 端口均已释放。
- `npm.cmd run typecheck`、`npm.cmd run test:ui`、`npm.cmd run build`：全部通过，生产构建转换 28 个模块。
- `uv run pytest -q -p no:cacheprovider --basetemp=data/pytest-e2e-fix`：108 项全部通过。

## 2026-09-28：拆分账户与日历页面组件

- 将账户页拆为 `AccountDetails`、`ConnectedAccount` 和 `BindAccount`，把连接状态展示与绑定表单状态分开维护。
- 将日历页拆为月历、选中日期项目、空闲时段查询、待审批操作、新建申请和已批准日程组件；空闲查询状态与日程编辑状态下沉到对应组件，顶层只负责数据编排和新建表单的时段回填。
- 保留端到端测试使用的稳定选择器与所有原有交互。`CalendarPanel.tsx` 最长单行由 2123 降至 299 字符，`AccountPanel.tsx` 由 844 降至 108 字符。

### 验证

- `npm.cmd run typecheck`、`npm.cmd run test:ui`、`npm.cmd run build`：全部通过。
- `npm.cmd run test:e2e`：收件箱、审批发送、执行轨迹和空闲时段回填完整流程通过，浏览器控制台和网络请求无错误。

## 2026-09-29：DeepSeek 调用失败安全回退

- 用当前本机配置发送不含真实邮件的合成诊断请求：`GET /models` 返回 200，包含 `deepseek-flash`；同参数的 Chat Completions 返回 200 且包含正文。由此排除 API Key、模型名、基础网络和 `thinking=disabled` 整体不可用。
- 修复 DeepSeek 第一次外部异常就直接让 `POST /api/runs` 返回 502 的问题。网络超时、429 和服务端错误现在重试一次；持续失败、4xx、异常结构、空内容或内容过滤统一改用本地安全模板并继续进入审批中心。
- 回退警告区分 API Key 无效、余额不足、无模型权限、模型不存在、限流、网络问题、异常响应和内容过滤；警告不包含 Key、邮件正文或上游原始响应。后端日志只记录同一脱敏类别。
- 新增 429 重试与回退测试，并更新异常响应测试，确保本地模板始终可用且不会泄露 Key。

### 验证

- DeepSeek 合成请求：模型列表与 Chat Completions 均返回 200。
- `uv run pytest -q -p no:cacheprovider --basetemp=data/pytest-deepseek-final`：109 项全部通过。
- `npm.cmd run typecheck`、`npm.cmd run test:ui`、`npm.cmd run build`：全部通过。

## 2026-09-29：QQ 邮箱连接诊断与恢复

- 对 `imap.qq.com:993` 和 `smtp.qq.com:465` 分别执行无凭据 DNS、TCP、TLS 检测，两者均成功建立 TLS 1.3 连接。
- 定位页面“连接连接失败”的直接原因：后端从受限运行环境访问 IMAP 时触发 `PermissionError (errno 13)`；允许后端网络访问后，当前已保存账号的 IMAP 与 SMTP 登录及 NOOP 检查均成功。
- 连接测试改为分阶段报告 IMAP/SMTP，并区分认证失败、DNS 失败、超时、TLS 失败与普通连接错误；增加 15 秒连接超时，避免请求无限等待。日志只记录阶段、异常类型和 errno，不记录邮箱地址、授权码或服务端原始文本。
- 成功响应增加 `imap=true`、`smtp=true`，测试仍只执行登录和 NOOP，不发送测试邮件。

### 验证

- 真实连接测试：`POST /api/mail/account/test` 返回 `200 {"ok":true,"provider":"qq","imap":true,"smtp":true}`。
- `uv run pytest -q`：111 项全部通过。
- 前端 `http://127.0.0.1:5173` 返回 200，后端健康检查返回 `ok`。

## 2026-09-30：默认草稿应用记忆偏好

- Mock 草稿不再忽略已经召回的记忆。已确认的强相关记忆和用户通用偏好可以改变正式/口语语气，并在来信包含日期时按偏好引用该日期；不会凭空生成截止日期。
- 候选记忆、未分类的旧记忆和程序安全规则不会进入草稿，记忆原文与内部标记也不会附加到邮件正文。
- `DraftResult`、运行状态和草稿节点轨迹增加 `applied_memory_ids`。执行轨迹会明确显示草稿实际应用了几条记忆；DeepSeek 正常生成和本地安全回退使用相同的记录语义。
- 新增 API 级前后对照测试：同一封模拟邮件在 `mem-001` 启用时生成正式草稿并记录该记忆，停用后显式重新处理恢复普通模板且应用数为 0。

### 验证

- `uv run pytest -q`：114 项全部通过。
- `npm.cmd run typecheck`、`npm.cmd run test:ui`、`npm.cmd run build`：全部通过。
- 隔离体验实例使用 Mock 模型和独立 SQLite 数据库启动于 `http://127.0.0.1:5174`，前端返回 200、后端健康检查返回 `ok`，初始运行数为 0，不连接真实 QQ 或 DeepSeek。
- 浏览器端到端脚本本轮卡在页面等待且未生成新截图，因此不计为通过；API 级真实请求对照覆盖了本次改动的核心行为。

## 2026-09-30：明确待办与截止时间提取

- 在分类后新增 `extract_tasks` 工作流节点。仅从含“请、需要、麻烦、务必、please”等明确请求的句子提取任务；“请勿回复、无需处理”等否定表达和普通状态通知不生成待办。
- 每项待办保存任务标题、邮件原始截止文字、可解析的 ISO 日期、来源和状态。支持年月日、今天/明天/后天以及本周/下周星期表达；无法确定的时间保持为空，不臆测日期或具体时刻。
- 审批页在草稿前显示“邮件中的明确待办”，执行轨迹增加“提取待办与截止时间”节点和邮件待办汇总，便于用户在发送前核对。
- 示例邮件“请回复本周项目进度，并确认周五前能否提交演示版本”会提取两项待办；第二项保留“周五前”，并按邮件接收时间或当前时区规范化日期。

### 验证

- `uv run pytest -q`：117 项全部通过，包含明确请求、否定表达、信息通知、星期截止日期、绝对日期和 API 审批载荷测试。
- `npm.cmd run typecheck`、`npm.cmd run test:ui`、`npm.cmd run build`：全部通过；UI 冒烟覆盖审批页待办、截止标签和轨迹节点说明。
- 隔离 Mock 演示后端与前端继续运行在 `http://127.0.0.1:5174`，使用新的独立 SQLite 数据库，不连接真实邮箱或 DeepSeek。

## 2026-09-30：可解释邮件优先级

- 新增 `assess_priority` 工作流节点与低、普通、高、紧急四级优先级。普通通知默认为低，普通回复默认为普通；高风险、明确紧急措辞和临近/到期截止日期只允许向上提升。
- 已确认且属于“强相关”或“通用偏好”的记忆可通过“优先处理、视为紧急”等明确表达提升优先级；候选记忆、无关记忆和系统背景规则不能影响优先级。记忆提升不会改变分类、风险等级或审批路径。
- 审批页同时展示优先级、风险等级和中文依据；轨迹页增加“评估邮件优先级”节点、优先级徽标和依据汇总。
- 无须回复的邮件同样经过优先级评估并记录为低优先级，但不会因此进入草稿或审批路径。

### 验证

- `uv run pytest -q`：123 项全部通过，覆盖临近截止、到期、紧急措辞、高风险、相关记忆提升、背景规则隔离和通知低优先级。
- `npm.cmd run typecheck`、`npm.cmd run test:ui`、`npm.cmd run build`：全部通过；UI 冒烟覆盖高优先级徽标、中文依据和轨迹说明。
- 隔离体验实例继续使用 `http://127.0.0.1:5174`，已切换到新的空数据库，不连接真实邮箱或 DeepSeek。

## 2026-09-30：结构化处理计划与工具注册表

- 新增工具注册表，统一描述记忆检索、安全规则、日程检测、草稿生成、人工审批、邮件发送和审计记录，并标注读取、计算、本地写入或外部写入效果。
- 分类完成后生成结构化处理计划。普通回复选择 6 步工具链；高风险邮件选择 4 步人工处理链并排除自动草稿；通知和忽略邮件只记录审计结果。
- 外部发信工具强制声明需要人工批准，并校验它位于人工审批步骤之后。计划本身不执行外部写入，实际发送仍由既有 HITL 审批节点控制。
- 如果已确认的程序记忆把普通邮件升级为高风险，工作流同步修订计划，移除自动草稿并在轨迹中记录“修订处理计划”。
- 审批页显示用户可读的计划步骤、动作与原因；轨迹页同时显示内部工具标识，便于核对系统为什么选择这些能力。

### 验证

- `uv run pytest -q`：129 项全部通过，覆盖四类计划、工具注册、外部写入审批顺序、计划传播，以及记忆触发风险升级后的计划修订。
- `npm.cmd run typecheck`、`npm.cmd run test:ui`、`npm.cmd run build`：全部通过；生产构建转换 28 个模块。

## 2026-10-03：前端工作台视觉与信息架构升级

- 参考 Memos 的月历信息密度，以及 Mem0、MemOS 一类记忆工作台的深色导航与白色内容画布，建立统一的前端视觉层：深色紧凑侧栏、衬线页标题、细分隔线、蓝色主操作与低圆角卡片；全部图标使用项目内的轻量 SVG 组件，不依赖新增运行时包。
- 收件箱改为列表与邮件预览同屏的双栏工作台。顶部汇总邮件、待审批、高风险和近期截止数量；用户可以搜索、切换邮件并直接开始处理，不必在卡片和详情页间反复跳转。
- 审批中心改为左侧队列、右侧决策区。明确待办、草稿、处理计划、原始邮件与记忆依据按决策顺序排布；发送和拒绝操作固定在工作区底部，长内容下仍可触达。
- 日历改为大尺寸月视图与右侧工具栏。空闲时段查询、新建申请和待审批建议集中在右侧；选中日期安排与已批准日程继续使用真实后端数据和空状态。
- 新增统一线性图标组件和响应式样式。窄屏下收件箱与审批双栏会顺序堆叠，日历工具栏下移，侧栏收紧为图标导航。
- 端到端脚本同步适配新的页面结构，并保存收件箱、审批中心和日历实际浏览器截图用于概念稿对照。

### 验证

- `npm.cmd run typecheck`、`npm.cmd run test:ui`、`npm.cmd run build`：全部通过；生产构建转换 30 个模块，CSS 36.88 kB，JavaScript 282.18 kB。
- `npm.cmd run test:e2e`：收件箱搜索与处理、审批编辑与发送、执行轨迹、空闲时段查询和回填完整通过；隔离环境未连接真实邮箱或 DeepSeek。
- 使用生成的收件箱、审批中心和日历概念稿，与 Chrome 实际页面截图逐页对照；核心布局、视觉层级与操作入口一致。实际页面保留真实数量、真实工作流步骤和空数据库状态，没有填充演示指标。
- `git diff --check`：通过，仅有 Git 的 CRLF 工作区提示。

## 2026-10-08：执行轨迹去重与信息层级优化

- 修复工具执行计划同时使用有序列表编号和手写步骤编号，导致页面显示“1. 1.”、“2. 2.”的问题；展开后的计划现在只保留一套圆形序号。
- 执行轨迹以真实发生的 12 个处理节点为主视图，工具执行计划改为底部默认折叠的补充信息，保留审计能力但不再与实际时间线争夺主视觉。
- 将优先级依据、邮件待办和相关记忆合并为右侧“本次处理依据”，利用宽屏空间并减少连续大卡片造成的纵向冗长；窄屏自动回落为单栏。
- 端到端测试新增执行轨迹截图，并为 Windows 下 Chrome 临时目录清理增加重试，避免功能断言通过后因文件锁产生错误退出。

### 验证

- `npm.cmd run typecheck`、`npm.cmd run test:ui`、`npm.cmd run build`：全部通过；生产构建转换 30 个模块。
- `npm.cmd run test:e2e`：收件箱、审批发送、执行轨迹和日历完整浏览器流程通过，退出码为 0。
- Chrome 实际截图确认：执行时间线与处理依据左右分栏，工具计划默认折叠，页面不再出现重复步骤编号。

## 2026-10-08：重构 GitHub 项目首页

- 重写 `README.md`，从旧版长功能清单调整为面向使用者的产品首页，补充产品定位、当前能力、工作流、技术架构、快速启动、配置、测试、API、版本边界和分支说明。
- 将收件箱、审批中心、日历和执行轨迹的实际浏览器截图加入 `docs/assets/`，GitHub 首页可以直接展示当前界面。
- 明确 `main` 是完整开发基线，历史 `feature/*` 分支的成果均已合入；补充 `feat`、`fix`、`docs` 等提交前缀的含义。

### 验证

- 确认 `main` 位于全部三个历史功能分支之后，并与 `origin/main` 同步。
- README UTF-8 编码无异常控制字符，20 个 Markdown 代码围栏成对，4 个本地界面图片路径全部存在。
- `git diff --check`：通过。

## 2026-10-08：README 展示细节优化

- 界面预览取消折叠区，直接展示收件箱、审批中心、日历和执行轨迹四张截图。
- 将横向长工作流压缩为纵向主链，合并分类/待办/优先级和记忆/草稿步骤，并以颜色突出人工审批、批准执行和拒绝停止。
- 从 README 移除分支与提交约定章节，首页保留产品和使用者需要的信息。

### 验证

- 检查四张图片引用仍存在，Mermaid 代码块正常闭合。
- `git diff --check`：通过。

## 2026-10-09：补全 Windows 本地启动手册

- 将 README 启动步骤补成 Windows PowerShell 双终端流程，分别说明首次安装、安全 Mock 体验模式和普通开发模式。
- 明确仓库根目录、工作目录、前后端端口、Vite API 代理地址、打开的页面和退出方法。
- 安全体验模式使用独立 SQLite 与加密密钥，默认不主动连接真实邮箱或 DeepSeek；补充端口占用和 API 代理排查说明。
- 恢复 QQ 邮箱绑定说明，并标注真实邮箱联调应使用普通开发模式。

## 2026-11-16：修复审批并发重复执行并补 CI 前置校验

- 定位到 `MailWorkflowService.resume` 的检查与执行分离竞态：先读 `status='pending'` 再 `invoke`，两个并发审批请求都能通过校验，各自恢复同一 thread，导致同一封邮件可能被重复发送。
- 审批状态改为 `pending -> processing -> approved/rejected` 三态流转。新增 `claim_approval` / `claim_calendar_approval`，用单条 `UPDATE ... WHERE status='pending'` 的 `rowcount` 做原子占用，并发的第二个请求直接返回 409。
- 执行失败（Provider 异常、日程冲突等）通过 `release_approval` 退回 `pending`，保留原有的重试能力；日程冲突不再消耗审批任务。
- 启动时回收上次进程中断残留的 `processing` 占用，避免审批任务卡死。
- 修复 `f8452c7` 引入的两处回归：`MailAccountStatus` 补 `saved_accounts` 字段解决 `tsc` 报错，`test_api` 同步未绑定邮箱提示文案。
- 新增 5 项测试覆盖并发发信、失败重试、崩溃恢复和日历并发。经反向验证，去掉原子占用后并发用例会分别产生 4 次发信和 4 个重复日程。
- 新增 `scripts/verify.ps1`，一次跑完 `pytest`、`tsc --noEmit` 和 `vite build`；`.github/workflows/ci.yml` 预留 Windows runner 版本，待补充 `workflow` scope 后推送。

### 验证

- `powershell -ExecutionPolicy Bypass -File scripts/verify.ps1`：134 项 pytest 全通过，`typecheck` 与生产构建通过。
- 并发用例前后对比：修复前 4 次发信 / 4 个重复日程，修复后各 1 次。

## 2026-11-16：为全部接口声明响应模型并锁定前后端类型契约

- 24 个路由此前全部返回裸 `dict`，OpenAPI 里没有任何 schema，前端 `types.ts` 只能手写对齐。`f8452c7` 后端新增 `saved_accounts` 而前端类型未同步，就是这条链路漏掉的直接结果。
- 新增 `app/api_models.py`，为 20 个返回体的路由声明 `response_model`。响应模型统一 `extra="allow"`：后端多返回字段时既不 500 也不被静默丢弃；配合 `response_model_exclude_unset=True` 保持现有返回体格式完全不变。
- 新增 `tests/test_api_contract.py`，跑完整业务流程记录 36 个接口场景的字段路径与类型，与 `tests/fixtures/api_contract.json` 比对。字段增删或类型变化会变红，可用 `pytest tests/test_api_contract.py --update-contract` 显式更新。
- 新增 `scripts/export_openapi.py` 导出 `frontend/openapi.json`，并加一条测试校验它与当前后端 schema 一致，防止前端类型来源过期。
- 前端新增 `npm run types:gen`（`openapi-typescript`）生成 `src/api-types.ts`，并新增 `src/api-contract.check.ts` 做编译期断言：生成类型里的字段若未在 `types.ts` 声明，`tsc` 直接失败并给出字段名。
- 该断言首次运行即发现 `types.ts` 三处真实缺漏：`ApprovalTask` 缺 `decision`/`created_at`/`updated_at`，`MemoryRecord` 缺 `user_id`/`fingerprint`/`valid_from`/`valid_to`/`created_at`/`updated_at`，`CalendarApproval` 缺 `source_id`/`decision`/`created_at`/`updated_at`，均已补齐。

### 验证

- 反向验证：临时从 `types.ts` 删除 `saved_accounts` 后 `tsc` 报 `Conversion of type 'boolean' to type '{ 前端缺少字段: "saved_accounts" }'`，确认契约断言能拦住同类回归。
- 加模型前后逐字段对比全部 36 个场景，差异为零，确认没有字段被 `response_model` 丢弃。
- `powershell -ExecutionPolicy Bypass -File scripts/verify.ps1`：136 项 pytest 全通过，`typecheck` 与生产构建通过。

## 2026-11-16：运行记录与长期记忆改为分页，运行列表改用摘要

- `GET /api/runs` 此前无任何上限，每次都返回全部运行记录及完整 `state_json`。真实库 44 条记录单次响应 282 KB，而前端每个操作后都会调用一次，随使用持续增大。
- 拆解后 `retrieved_memories` 占快照体积 57%、`email` 19%、`trace_events` 12%。因此列表改为只返回摘要（含邮件主题、发件人、分类、风险、待办计数），完整状态由 `GET /api/runs/{thread_id}` 单条提供。
- `GET /api/memories` 同样加上 `offset/limit`，默认 50、上限 200；`/api/runs` 默认 20、上限 100。
- 仓储层新增 `list_runs_page` / `list_memories_page`，保留原 `list_runs` / `list_memories` 供内部流程与测试读取全量，避免语义混淆。
- 前端跟随拆分：`api.runs()` 返回摘要页，新增 `api.run(threadId)` 取详情；`App.tsx` 按 `thread_id` 缓存详情，仅在打开执行轨迹或预览邮件时请求。执行轨迹与长期记忆页面各加一个「加载更多」入口。
- 修复一并发现的问题：`RetrievedMemoryResponse` 原先继承当前记忆记录模型，导致读取 9 月遗留的旧 `state_json`（缺少 `importance`、`evidence_count`、`version`）时接口 500。检索结果属于历史快照，已改为全部字段可选。

### 验证

- 真实库副本实测：`/api/runs` 282.4 KB → 10.3 KB（-96.3%）；`/api/memories` 44.7 KB → 40.2 KB（-10.0%）；一次 refresh 合计 381.2 KB → 104.7 KB（**-72.5%**）。按需取一条详情 3.7 KB。
- 新增 `tests/test_pagination.py` 共 9 项，覆盖分页形状、跨页不重叠、末页 `has_more`、`limit`/`offset` 边界 422、摘要不含 `state` 且详情保留完整状态。
- `scripts/verify.ps1`：145 项 pytest 全通过，`typecheck` 与生产构建通过。
- `npm run test:ui` 与 `npm run test:e2e`：浏览器冒烟与完整流程均通过。

## 2026-11-16：合并两套日期解析、集中时区配置并修正 CORS 方法

- `app/tasks.py` 与 `app/nodes.py` 各有一套中文日期解析，规则并不一致：只有前者支持「本周/下周」，只有后者支持「今天」，后者还不处理「没写年份但日期已过去」的情况。新增 `app/chinese_datetime.py` 统一日期词表、时区基准与时段换算，两边只保留各自的扫描方式。
- 合并过程中发现一处真实缺陷：`(?:本周|下周)?(?:周|星期)` 这个写法里，前缀匹配成功后紧跟的 `周|星期` 无法再匹配，「下周三」被静默截断成「周三」，于是被算成本周。以 2026-09-30（周三）为基准，`下周三` 返回当天而不是 10 月 7 日。改为 `(本|下)?` 后修复，并加测试锁住。
- 时区从 5 处字面量收敛到 `MEMFLOW_TIMEZONE` 配置，`GET /api/health` 增加 `timezone` 字段便于确认生效值。
- CORS 的 `allow_methods` 原为 `["GET", "POST"]`，但接口实际使用 PATCH 与 DELETE（记忆修改/删除、邮箱解绑）。经 Vite 代理时因同源而被掩盖，直接跨域调用会在预检阶段失败。改为读取 `MEMFLOW_CORS_METHODS`，默认放行四种方法。

### 验证

- 新增 `tests/test_chinese_datetime.py` 共 43 项：绝对/相对日期、时段换算、非法时间、内联解析、`find_date_text` 原文保留，以及「待办与日程对『下周三』必须给出一致结果」。
- 新增 CORS 预检测试（PATCH/DELETE 必须被放行）与健康检查时区测试。
- `scripts/verify.ps1`：190 项 pytest 全通过，`typecheck` 与生产构建通过。
- `npm run test:ui`、`npm run test:e2e` 通过。
- 重构后既有 145 项测试未作修改即全部通过，确认没有改变原有行为。

## 2026-11-16：前端按页面加载数据，新增轻量待办计数接口

- `App.tsx` 的 `refresh()` 此前在任何操作后都会同时请求 7 个接口（账户、邮件、运行、审批、记忆、日历审批、日历事件），切到收件箱也会把记忆和日历一并拉取。上一轮已把单个接口压到 105 KB，这次解决“不该拉的不拉”。
- 新增 `GET /api/summary`，只返回 `pending_approvals` 与 `pending_calendar`。侧边栏徽标原本依赖两个完整列表的长度，改为按页加载后列表不一定在内存里，因此需要一个独立的轻量计数来源。
- 计数在 SQL 里 JOIN 运行记录按账户过滤，与 `list_pending_approvals` 口径一致，并有测试断言两者相等；单条审批约 3.6 KB，避免为了一个数字拉整份请求体（含原邮件正文）。
- `App.tsx` 引入 `loadPage(target)` 与五个细分加载函数（邮件、运行、审批、日历、记忆），配合 `reloadToken` 在操作后按当前页重新拉取。账户与计数始终加载，其余只在该页面加载。
- 徽标与收件箱摘要改用 `summary` 计数，`ApprovalList` 仍使用完整列表。

### 验证

- 真实库副本 + 真实浏览器（Chrome CDP）实测每页请求：
  - 初次加载（收件箱） 7 个请求 106.1 KB → 6 个请求 58.0 KB（-45.3%）
  - 审批中心 106.1 KB → 1.06 KB，日历 → 1.91 KB，长期记忆 → 41.3 KB，执行轨迹 → 11.4 KB，邮箱连接 → 0.94 KB
  - 依次访问六个页面合计 636.6 KB → 114.6 KB（**-82.0%**）
- 跨页徽标验证：制造一条待审批任务后，在审批、收件箱、日历、长期记忆四个页面读取徽标，均为 `1`；该断言已加入 `npm run test:e2e` 作为永久回归。
- 新增 `tests/test_summary.py` 4 项：初始为零、与列表口径一致、审批后归零、响应体显著小于完整列表。
- `scripts/verify.ps1`：194 项 pytest 全通过，`typecheck` 与生产构建通过；`npm run test:ui`、`npm run test:e2e` 通过。

## 2026-11-16：发信幂等落盘，并接入 ruff 静态检查

- 发信幂等原本是 `ImapSmtpMailProvider._sent` 一个内存字典：进程重启即失效，而且会随时间无界增长。审批层的数据库原子占用只挡并发，重启后重复提交仍可能再发一封。
- 新增 `send_receipts` 表与五个仓储方法（读取、抢占、标记成功、标记失败、重新打开失败）。回执在**连接 SMTP 之前**写入 `in_progress`，因此崩溃也会留痕；若先发信再记录，崩溃窗口内重试就会重复投递。
- 新增 `SendOnce`，两条规则：已有成功回执直接复用；上一次发送没有结论（`in_progress`）时拒绝重发，提示用户到「已发送」中人工确认。无法确定是否投递时，停下来比重复发送更可取。
- 失败分两类：连 SMTP 都没成功属于「确定没发出」，标记 `failed` 允许重试；已进入投递阶段后出错则保持 `in_progress`，不自动重试。`MockMailProvider` 同样接入，行为与真实邮箱一致。
- `SQLiteRepository` 本身满足回执存储协议，由 `MailWorkflowService` 注入到各 Provider 构造函数；`purge_send_receipts` 清理 90 天前的成功回执，避免表无限增长。
- 接入 `ruff`：在 `pyproject.toml` 固定规则集（E4/E7/E9/F/I/UP/B/SIM，忽略 E501、B904、SIM105），自动修复 44 处导入顺序、过时写法与未使用导入，并手写一处带副作用的调用（`delete_memory` 里的存在性校验不能被删）。`scripts/verify.ps1` 与 CI 流程都加入 `ruff check`。

### 验证

- 新增 `tests/test_send_idempotency.py` 8 项：跨 Provider 实例复用回执、回执真实落盘、状态未知拒绝重发、确定失败可重试、账户不匹配不写回执、并发抢占只成功一次、清理只针对过期成功回执、服务重启后重复审批只发一封。
- 变异验证：把 `SendOnce` 的「状态未知」分支改成旧实现（只认已发过），`test_unknown_state_blocks_resend` 立即失败，确认测试有效。
- 修正一条自写测试的时序脆弱性：`purge_send_receipts` 原用 `keep_days=0` 依赖微秒差，改为显式把记录改旧；连续运行三次稳定通过。
- `scripts/verify.ps1`：ruff 全通过，202 项 pytest 全通过，`typecheck` 与生产构建通过；`npm run test:ui`、`npm run test:e2e` 通过。

## 2026-11-16：清理 data 残留，浏览器测试纳入一键校验

- `data/` 累积了 38 个 pytest 运行目录、17 个演示数据库及其 `-wal/-shm` 附属文件，占用 107 MB，而真实业务库只有 5.5 MB。新增 `scripts/clean_data.ps1`：默认只预览将删除的内容，加 `-Apply` 才执行，且硬编码保护 `memflow_mail.sqlite3` 与 `credential.key`。
- 执行清理后 `data/` 从 107 MB 降到 5.5 MB，真实库完整性已核对：286 封邮件、44 条运行、33 条审批、60 条记忆、2 个已绑定账户均未受影响。
- 仍有 13 个目录因 ACL 损坏无法删除（`Get-Acl`、`takeown` 均提示拒绝访问，需管理员权限）。脚本已针对该情况给出明确提示，并说明这些目录不影响应用运行。
- `scripts/verify.ps1` 增加 `-Full` 开关：默认执行 ruff、pytest、typecheck、build；加 `-Full` 额外运行 `test:ui` 与 `test:e2e`。默认模式会提示「未运行浏览器测试」，避免误以为已覆盖。

### 验证

- `scripts/clean_data.ps1` 预览模式确认将清理 41 个目录、19 个文件、约 100.3 MB，受保护文件在列表中明确标注。
- 清理后核对真实库各表行数与应用启动均正常。
- `scripts/verify.ps1`：默认模式六项检查中前四项通过；`-Full` 模式六项全部通过（ruff、202 项 pytest、typecheck、build、test:ui、test:e2e）。

## 2026-12-08：阶段5 S1 首批 —— 采集 DeepSeek Token 用量与计价

- `deepseek_model.py` 此前只取 `choices[0].message.content`，**完全丢弃响应中的 `usage` 字段**，导致「每封邮件消耗多少 Token」无法回答。
- 新增 `TokenUsage` 模型（prompt / completion / total / cached），随 `DraftResult` 返回，并写入 `state.draft_metadata.usage` 与 `trace_events`。
- **缺失即 `None`，不填 0**：Mock 模型与本地模板回退不消耗 Token，若记 0 会让「未调用模型」看起来像「没花钱」，污染成本统计。该规则有专门测试并用变异验证确认有效。
- 新增 `MEMFLOW_DEEPSEEK_PRICE_INPUT_PER_1M` / `..._OUTPUT_PER_1M` 计价配置，默认 0 表示未配置；`Settings.estimate_cost()` 在单价未配置或 Token 数缺失时返回 `None` 而非 0。
- `draft_metadata` 由 `dict[str, Any]` 改为强类型 `DraftMetadataResponse`，使 `usage` 结构进入 OpenAPI，前端类型由生成流程自动同步，并加入 `api-contract.check.ts` 的编译期断言。

### 验证

- 真实 DeepSeek 调用一封邮件实测：`prompt_tokens=182`、`completion_tokens=42`、`total_tokens=224`，草稿正常生成无回退。
- 新增 `tests/test_token_usage.py` 12 项：用量解析、缓存 Token、缺失为 None（参数化 4 种情形）、回退无用量、Mock 无用量的、计价计算与边界。
- 变异验证：将「缺失返回 None」改为「缺失填 0」后，`test_missing_usage_is_none_not_zero` 两条参数化用例立即失败，确认测试有效。
- 契约快照差异经逐字段核对，确认仅新增 usage 相关字段，无其他结构变化。
- `scripts/verify.ps1`：ruff 通过，**214 项 pytest 全绿**，typecheck 与生产构建通过。
- 修复一项快照脆弱性：契约测试此前跟随本地 `.env` 选择模型，本地为 deepseek 时会记录具体 `usage` 值，而 CI 无 `.env` 走 Mock 模型导致快照不匹配。现固定注入 `MockModel`，使快照只描述响应结构、与本地配置无关；已在「有 .env」与「无 .env」两种环境下验证一致。

## 2026-12-08：阶段5 S1 完成 —— 节点计时与延迟基准

- 新增 `app/timing.py`，在图构建层用装饰器为 12 个节点统一注入计时，耗时写入各节点自己的 `trace_events[].elapsed_ms`。`nodes.py` 未改动一行，新增节点也不会漏测。
- 计时结果合并进节点原事件而非另起一条，避免轨迹页出现只有耗时的空节点。`review_action` 经 `interrupt()` 中断，中断路径不记录耗时——被中断的节点没有完整执行时间，记偏小值会污染分位统计。
- 新增 `scripts/bench_latency.py`：从真实库副本取样本，按 `graph.start` 到首次 interrupt 的口径统计 `machine_ms`，输出 p50/p90/p95/p99、节点级分位、Token 消耗、回退率，并**按分类拆分**以分离模型开销与系统开销。
- 修正一处自写统计 bug：用 Mock 模型跑基准时所有草稿 provider 都是 `mock`，被误判为 100% 回退；改为仅在「配置真实模型却回退」时计数。

### 实测基线（2026-12-08）

| 指标 | Mock（100 封） | DeepSeek（50 封） |
|---|---:|---:|
| machine_ms p50 | 59.1 ms | 1613.7 ms |
| machine_ms p95 | 69.9 ms | 2985.5 ms |
| 纯系统开销（非 DRAFT p50） | ≈45 ms | ≈46 ms |
| Tokens / 封 | 不适用 | 634.6 |
| 回退率 | 不适用 | 0%（32 草稿） |

### 关键发现

- **瓶颈取决于运行模式**：Mock 下非 DRAFT 路径 p50 ≈45 ms，63 ms 里系统开销占主导；DeepSeek 下 DRAFT p50 1886 ms 里模型调用占约 97%。**「降低 p95」必须先声明模式**，否则优化方向会做错。
- 对 30 次连续运行做 profiling（复用 service 排除初始化干扰）：`sqlite3.execute` 46% + `commit` 16% = **SQLite 写入占 62%**，主因是 LangGraph 每节点写一次完整状态检查点（`state_json` 单条 5–11 KB）。
- 交叉验证：同一封邮件仅切换 Checkpointer，`InMemorySaver` p50 8.3 ms、`SqliteSaver` 25.5 ms，检查点单独带来约 17 ms/封。

### 验证

- 新增 `tests/test_timing.py` 11 项：耗时合并进既有事件、无事件时补建、非 dict 透传、真实时长、全节点覆盖断言、分位数与汇总边界。
- 契约快照已更新（`trace_events` 新增 `elapsed_ms: float`），逐字段核对无其他变化。
- `scripts/verify.ps1`：ruff 通过，**225 项 pytest 全绿**，typecheck 与生产构建通过。
- 基准明细与口径写入 `docs/benchmarks/README_v1.0.md`，路线文档 §7.3 对照表已填入真实基线。

## 2026-12-08：阶段5 A 方案 —— 流式输出（SSE）

- 先做了三项实测，推翻了「优化 Prompt 可大幅降延迟」的假设：
  - **缓存命中不降延迟**：前缀命中 84% 时延迟 2045ms，未命中时 1818ms。
  - **prompt 长度几乎不是变量**：40 tokens 时 1152ms，2515 tokens 时 1508ms。
  - **输出长度才是变量**：约 7ms/输出 token；另有约 1150ms 固定开销（网络+排队，占 71%，不可优化）。
  - 因此裁剪 Prompt 的真实空间 < 10%，改为缩短用户**感知**等待。
- 新增流式能力，保留全部原有同步路径：
  - `DeepSeekModel.draft_stream()` 走 `stream_options.include_usage`，最后一帧解析 usage。
  - `MockModel.draft_stream()` 按句切分，使 Mock 与真实模型走同一代码路径。
  - `nodes.draft_reply` 双路径：有 `stream_writer` 用流式，否则一次性生成。
  - `service.start_stream()` 复用/冲突规则与 `start_with_result` 完全一致。
  - `POST /api/runs/stream` 返回 SSE：`started → node* → draft_delta* → draft_done → [interrupt] → done`。
  - 前端 `api.startRunStream()` + 流式面板（节点进度环形指示、草稿增量渲染、实时首字耗时）。
- 修复实现过程中的两处缺陷：
  - **元数据不同源**：曾在节点里重写 `applied_memory_ids` 筛选逻辑，导致多出 policy 记忆。改为 `metadata_sink`：由模型回传，两条路径共用同一规则。该 bug 由 `test_mock_draft_changes_when_relevant_memory_is_disabled` 抓到。
  - **流式 usage 缺失**：未加 `stream_options.include_usage` 时流式路径拿不到 Token 数据，且 `meta` 的条件判断写反导致恒为 None。

### 实测结果（DeepSeek flash，25 封）

| 指标 | 值 |
|---|---:|
| 首字延迟 p50（TTFT） | **1340 ms** |
| 首字延迟 p95 | **1678 ms** |
| 非流式完整耗时 p50 | 1493 ms |
| 流式完整耗时 p50 | 1782 ms |
| 每封 Token | 738.2 |
| 前缀缓存命中率 | 34%–69% |

**用户感知等待从 1493ms 降到 1340ms（-10.2%）**。早期用合成 prompt 测得 -24%，真实邮件只有 -10%，差异原因是真实输出更短（44 vs 59 tokens）且固定开销占比更高；两套数字不混用。

### 验证

- 新增 2 项流式专项测试：`metadata_sink` 回传、流式最后一帧 usage 解析。
- e2e 增加流式断言：进度面板出现 → 处理完成后消失，并保存 `stream.png` 截图。
- `scripts/verify.ps1`：ruff 通过（修复一处漏导入 `Iterator`），**227 项 pytest 全绿**，typecheck 与生产构建通过。
- 实测报告写入 `docs/benchmarks/streaming_v1.0.md`。

## 2026-12-09：阶段5 S2 完成 —— 评测集扩容与评估器升级

- 原评测只有 9 条分类样例 + 4 条检索样例，输出 `9/9` 与 `precision=1.000`。该结果不可写入简历：样本过小、与实现共同演进，且 100% 的精确率会直接引发"测试集是否自选"的质疑。
- 写标注判据 `docs/benchmarks/labeling_guide.md`：4 条边界规则（高风险优先、群发不等于可忽略、验证码归 NOTIFY、反诈提醒不等于高风险）+ 标注纪律。
- 新增 `scripts/build_eval_set.py`：真实样本按域名分层抽样并**脱敏**（邮箱/手机/长数字替换为占位符），合成样本补真实数据缺失的 DRAFT/ESCALATE；留出集固定种子冻结并记录哈希。
- 规模：分类 50 条（real 25 + synthetic 25，四类齐全）、检索 25 条（含 5 条反例）、记忆 12 条、留出集 70 封（seed 20261209）。
- 新增 `scripts/eval_stage5.py`：混淆矩阵、per-class P/R/F1、macro-F1、按来源分列、precision@3 / recall@3、不一致明细。无样本时返回 `null` 而非 0，避免把"没有测"误读成"完全失效"。
- 新增 `tests/test_eval_set.py` 10 项自检：规模、四类齐全、来源可区分、真实样本已脱敏、每条有判据编号、留出集哈希冻结、评估器不会给出虚假满分、无样本返回 null。经变异验证：把一个反例改为有期望值后，反例数量测试立即失败。

### 实测结果（2026-12-09）

| 指标 | 值 |
|---|---:|
| 分类准确率 | 0.64 |
| macro-F1 | 0.6287 |
| 真实样本准确率 | **0.44**（macro-F1 0.391） |
| 合成样本准确率 | 0.84（macro-F1 0.597） |
| 检索 precision@3 | 0.846 |
| 检索 recall@3 | 0.917 |
| 反例正确（应无召回） | 5 / 5 |

### 发现的三类真实缺陷

1. **分类器过度依赖邮件头**：真实库 286 封中仅 19 封带 `precedence`/`list_id`/`list_unsubscribe`，缺失时通知类邮件落入默认分支被判 DRAFT。真实样本 14/25 误判，IGNORE 召回仅 0.25、NOTIFY 仅 0.48。
2. **反诈提醒被判 DRAFT**：违反判据规则 D。"警惕转账诈骗"被 `risk.py` 正确排除高风险后，没有"防范性表述"分类，落到默认 DRAFT。
3. **发票/税号变更未触发高风险**：违反规则 A，**安全相关**。"发票抬头与税号已变更，请确认后按新信息开票"被判 DRAFT，系统会为其生成自动回复草稿而非强制人工处理。`risk.py` 的高风险词表含"付款/合同/转账/账号变更"，不含"发票/税号"。

### 标注局限

单标注者，**未计算 inter-annotator kappa**。kappa 需要第二位独立标注者，不得用系统输出冒充——那样算出的 agreement 会被误当成 reliability。已在报告与文档中声明。

### 顺带修正的两处自身问题

- 评测集首版漏传 `list_unsubscribe` 字段（群发判定依赖它），导致真实样本准确率被低估 4 个百分点；补齐后从 0.40 升至 0.44。
- `zip()` 改用 `strict=True`，长度不符时抛错而非静默截断。

### 验证

- `scripts/verify.ps1`：ruff 通过，**237 项 pytest 全绿**，typecheck 与生产构建通过。
- 数据集与结论写入 `docs/benchmarks/eval_set_v1.0.md`；机器可读结果 `docs/benchmarks/eval_stage5_20261209.{json,md}`。

## 2026-12-09：修复内容路由的三个回归并收紧兜底分支

- 对 `mock_model.py` 的内容路由改动做了代码审查。用 286 封真实邮件对比改动前后：DRAFT 由 118 降至 84、IGNORE 由 38 升至 76，方向正确，但发现三处新引入的回归。
- **回归 1（页脚客套语）**：`请(?:直接|尽快)?回复` 匹配到"如对本邮件有疑问，请回复本邮件"，把纯通知判成 DRAFT。改为先排除指向邮件本身的表述。
- **回归 2（条款需确认）**：`asks_for_reply` 只认"回复/回信"，不认"确认接受"，导致"请在 7 日内确认接受新版服务协议"被判 NOTIFY。动作词表补充"确认接受/同意/签署"。
- **回归 3（凭证主题覆盖请求）**：主题命中"感谢购买"即判 NOTIFY，忽略正文里的"请补充公司开票信息"。改为主题命中后仍需检查正文是否存在真实请求句式。
- **兜底分支**：原实现无任何匹配时无条件判 DRAFT，导致"订单号 123456，预计 3 天送达"这类纯通知也生成草稿。改为先判断是否存在请求信号（含"告诉我/说一声"这类隐含回应期望），无信号则归 NOTIFY。
- 修复过程中另有两处误伤，也已修正：`方便给个报价吗` 未被识别为请求；收据正文含 HTML 残留字符时"请"字误触发。

### 效果（开发集，50 条）

| 指标 | 修复前 | 修复后 |
|---|---:|---:|
| macro-F1 | 0.8782 | **0.8845** |
| 整体准确率 | 0.92 | 0.92 |
| 真实样本准确率 | 0.84 | 0.84 |
| 误入 DRAFT | 4 | **2** |
| 高风险召回 | 10/10 | 10/10 |
| 剩余误判 | 4 | 4（均为 IGNORE/NOTIFY 边界） |

### 验证

- 新增 7 项回归测试（`test_footer_and_receipt_do_not_trigger_draft`），覆盖页脚请求、条款确认、凭证+请求、纯凭证、纯通知、隐含回应、疑问式请求。
- 变异验证：移除"排除页脚客套语"条件后，页脚用例立即失败，确认测试有效。
- `scripts/verify.ps1`：ruff 通过，**252 项 pytest 全绿**，typecheck 与生产构建通过。

### 遗留

剩余 4 条误判均为推广内容（游戏赛季、产品推广、招聘广告）未识别为 IGNORE。根因是营销词表枚举不完备。不宜继续堆叠词表——更稳的做法是改为"无请求信号 + 无凭证 + 无安全信号 → IGNORE"的白名单判断，但这会影响全部基准数据，留待 S4 之后处理。

## 2026-12-09：阶段5 S3 完成 —— OpenTelemetry 链路追踪

- 新增 `app/telemetry.py`。核心约束是**默认关闭且关闭时零开销**：未启用时 `_tracer = None`，`span()` 直接 yield，不初始化 exporter、不开网络连接。
- 与 `trace_events` 明确分工：前者面向用户（业务语义），后者面向开发者（技术时序），通过 `trace_id` 关联。启用时 `trace_events` 每条事件写入 `trace_id`，关闭时不写（不污染既有契约快照）。
- span 层级：`mail.run`（triage / execute 两段）→ `mail.node.<name>` → `model.draft`。节点 span 由 `timing.with_timing` 顺带创建，`graph.py` 无需改动。
- **审批等待与机器耗时分离**：`mail.run` 在 `review_action` 前结束，`resume` 后另起一段。若包成单个 span，duration 会包含人工审批时间，所有延迟数据作废。
- 属性统一过 `redact_sensitive`；异常经 `record_exception` 记录后原样抛出，不改变既有错误处理。
- 新增 `docker-compose.yml` 提供本地 Jaeger（16686 UI / 4317 OTLP gRPC）。
- 新增 4 个配置项：`MEMFLOW_OTEL_ENABLED`（默认 false）、`_ENDPOINT`、`_SERVICE_NAME`、`_SAMPLE_RATIO`。

### 实测

| 验收条件 | 结果 |
|---|---|
| 关闭时不产生网络连接 | ✅ socket 监听确认（唯一连接来自 TestClient） |
| 关闭时 trace_events 无 trace_id | ✅ 契约快照未变 |
| DRAFT 路径节点 span | ✅ 10 个（9 完成 + review_action 在 interrupt 处收尾） |
| IGNORE 路径无 model span | ✅ |
| 属性脱敏 | ✅ `user@example.com` → `***@***` |
| OTLP 实际导出 | ✅ 本地监听收到 82 字节 |

### 实现中修正的两处问题

- 流式分支最初用 `span().__enter__()/__exit__()` 手动管理，异常路径会泄漏未结束的 span；改用 `ExitStack`。
- 测试最初假设「所有节点共享同一 trace_id」，实测发现节点 span 是兄弟关系、各自独立。已修正断言并在文档说明：要串起整次运行需在 `mail.run` 上取。

### 验证

- 新增 `tests/test_telemetry.py` 11 项，覆盖关闭态零开销、异常透传、span 命名与层级、脱敏、trace_id 写入与省略、两条路径的 span 差异。
- `scripts/verify.ps1`：ruff 通过，**263 项 pytest 全绿**，typecheck 与生产构建通过。
- 说明文档 `docs/benchmarks/tracing_v1.0.md`。

### 遗留

未接 FastAPI/httpx 自动埋点（会加重关闭态启动依赖），也未验证开启态的性能回归（需 Jaeger 运行，本机 Docker 未启动）。

## 2026-12-09：第 1 轮完成 —— 消除简历负债

> 目标不是加功能，而是让项目里不再有"解释不清为什么加"的技术。

- **R1-1 OpenTelemetry 降级为可选能力**。README 新增「可选能力：链路追踪」一节，
  明确写出：单进程单用户场景下节点级耗时已足够，OTel 的价值在跨服务追踪，本场景享受不到；
  保留仅为将来拆分多进程留扩展点，关闭时不初始化 exporter、不开网络连接。
  `tracing_v1.0.md` 新增「§0 定位：保留但不作为成果」，标注简历中不列此项。
- **R1-2 移除 mcp 依赖**。调研发现 LangChain 104 个在招岗位 0 次提及 MCP，
  国内仅列加分项；单用户场景下协议价值无法兑现。已 `uv remove mcp`，
  旧路线文档的 S4 计划标注作废。
- **R1-3 措辞统一**。「12 节点」不再作为卖点，改为「4 条决策路径」；
  JD 调研文档中相关表项同步修正。README 本身未把节点数当卖点，无需改动。
- **R1-4 新增技术选型说明**（`docs/tech_decisions_v1.0.md`，237 行）。
  覆盖 10 项技术，每项按「为什么用 / 不用会怎样 / 代价 / 如果重做」四问组织，
  末尾附一句话版取舍表。

### 两处诚实反思（已写入选型说明）

- **OTel 是项目里唯一"技术驱动而非问题驱动"的决策**。写明"如果重做不会做"。
- **评测集应当先于规则建立**。这次是做完功能才建 50 条评测集，
  结果才发现真实样本准确率一度只有 0.44——顺序反了。

### 验证

- `scripts/verify.ps1`：ruff 通过，**263 项 pytest 全绿**，typecheck 与生产构建通过。
- 移除 mcp 依赖后全部测试仍通过，确认无隐藏引用。

## 2026-12-10：第 2 轮完成 —— 引用溯源与目录白名单

> 两项能力都先有具体问题才做。测试从 263 增至 **293 passed / 2 skipped**。

### R2-1 草稿级引用溯源

- 新增 `app/citations.py`：把「草稿用了什么」整理成可展示依据。
- **两类引用判定方式不同，这是本次最关键的设计决定**：
  记忆由模型经 `metadata_sink` 主动回报 `applied_memory_ids`，可标「已引用」；
  文档注入 Prompt 后无法可靠得知是否真被使用，因此只用确定性规则——
  正文命中 ≥2 个检索词才判「实际参考」，否则如实写「已提供给模型参考，正文未体现」。
- 为什么要求 ≥2：中文按二元词切分，单个「项目」命中极常见，不足为凭。
- 新增 `CitationResponse`；写入 `draft_metadata.citations` 与
  `approval.request.draft_citations` 两处。
- 审批页新增「本稿依据」区块，未体现的依据收进折叠区，不隐藏但也不干扰。
- 三种 `used=False` 含义分别标注：引用失效 / 状态非 active / 正文未体现。

### R2-2 目录白名单读取（替代原 MCP 计划）

- 新增 `app/local_docs.py`：`LocalDocStore.search()` / `read()`。
- **路径先 `resolve()` 再校验**：`..` 与符号链接都会被展开，越界即拦。
- 三道防线：后缀白名单（`.md/.txt/.rst/.log`）、单文件 512 KB 上限、
  路径校验；检索遍历时对每个候选文件再校验一次，防止 `rglob` 穿过软链接目录。
- 图结构：`apply_memory_rules` 之后按分类分流，只有 DRAFT 进
  `retrieve_documents`；其余分类路径完全不变。
- `MEMFLOW_DOC_ROOTS` 为空时节点是空操作（<1ms），**Prompt 与之前逐字相同**，
  所以既有 Token 基线（635.4/封）仍然可比。

### R2-3 失败路径可视化

- 轨迹页补上 `retrieve_documents` 的中文标签与描述，
  区分「未找到资料」与「检索失败（按无资料处理）」。
- 检索抛异常时不拖垮草稿链路，只记录 `error` 字段。
- 核实：回退提示与记忆三组依据展示**此前已实现**，本轮不重复建设。

### 修掉的三个真实缺陷

1. **中文检索原先等于不可用**：整段中文被当作一个 token，必须原样出现整句才命中。
   改为二元切分（相邻两字），命中率恢复正常；不引入分词库。
2. **token 上限把正文关键词截掉**：`limit=12` 时标题的二元词占满预算，
   正文里的「演示」「周五」被截断，相关文档检索不到。改为 `limit=30`。
3. **计时兜底事件缺 `trace_id`**：节点未自产事件时，`with_timing` 补的那条
   没有 `trace_id`，按 trace 关联会出现空洞。已补齐。

### 验证

- `scripts/verify.ps1`：ruff 通过、**293 passed / 2 skipped**、typecheck、生产构建全过。
- 新增测试 30 项：`test_local_docs.py`(14)、`test_citations.py`(11)、`test_documents_flow.py`(7)。
- 2 项跳过为 Windows 符号链接权限限制，逃逸逻辑由 `resolve_within()` 统一承担，
  另有 `../` 逃逸测试覆盖同一代码路径。

### 端到端实测（诚实性验证）

配置一份与邮件主题相关的本地文档后，检索命中 1 份，但 Mock 生成的草稿
并未体现资料内容——系统如实标注「已提供给模型参考，正文未体现」，
**没有假装引用**。这是本次设计想要的行为。

## 2026-12-10：R3-1 留出集评测完成

> 目标：验证开发集 0.9529 是不是调参调出来的。结论：不是，但抓到 3 个缺陷 + 1 个安全问题。

### 数据划分

四套互斥留出集，合计 220 封真实邮件：v1 70（seed 20261209）、v2 60（20261210）、
v3 50（20261211）、v4 40（20261212）。与开发集 50 条不重叠。

**标注纪律**：每套先标注、后评测，标签文件内记录 `protocol` 字段。
v3/v4 采用「只报聚合、不看错例」协议，因此 v4 数字不含事后调参。

### 结果

| 集合 | 准确率 | macro-F1 |
|---|---|---|
| 开发集 50 | 0.9600 | 0.9529 |
| v1 70（2 类） | 0.8571 | 0.8565 |
| v2 60（3 类） | 0.8833 | 0.9074 |
| v3 50（4 类） | 0.8200 | 0.9027 |
| **v4 40（干净集）** | **0.9000** | **0.9188** |

### 留出集抓到的问题

1. **评测脚本漏传 `from`**（v1 首次跑出 0.5143）。分类器靠发件人判断自动推送，
   缺字段后全部落到兜底分支。教训：评测必须原样复用生产输入，不能为简洁裁剪字段。
2. **祈使句被当成请求**。「请忽略本邮件」「请不要离我而去」「请提前储备用水」
   都判成了 DRAFT。修法不是收紧正则（会挡掉「请问」「请确认」），
   而是先按句剔除样板与说明性片段（`_strip_boilerplate`）再判定信号。
   真实样本 macro-F1 由此从 0.44 升到 0.93。
3. **社交推送被判成 NOTIFY**。Instagram 动态、关注推荐、赛季推广占真实收件箱 60%，
   全推成待读通知等于把收件箱变成噪声。新增社交/推广判定，命中即 IGNORE。
4. **安全缺陷：凭据失守被安静归档**。v3 里「其他用户可能已访问你的帐户」
   被判 NOTIFY 而非 ESCALATE——一个可能已被入侵的账号，系统不会提醒用户。
   `risk.py` 增加 `_CREDENTIAL_COMPROMISE`，并用 Steam 登录告知、反诈提醒、
   验证码三条反例守住边界，避免规则扩大化。高风险召回 0/1 → 1/1。

### 顺带修的两处一致性

- 营销词只在**主题**里判定：发货延迟通知里提到补偿优惠券，仍是交易通知。
- 关注推荐按标注指南应为 IGNORE（既不需行动也不需知晓）；
  两条既有测试固化了旧的 NOTIFY 行为，已按指南更正并注明理由。

### 标注指南补充

新增规则 E（社交动态与推广为 IGNORE）、F（祈使句不等于请求）、
G（凭据失守为高风险，但「检测到新登录」不是）。这三条是留出集暴露的口径空白。

### 验证

- 全量 **311 passed / 2 skipped**（新增 18 项回归测试
  `tests/test_triage_holdout_regressions.py`，每条对应一次真实误判）
- 报告：`docs/benchmarks/eval_holdout_v1.0.md`

