# MemFlow Mail（第一版：可信邮件与日程工作台）

MemFlow Mail 是一个基于 LangGraph 的个人邮件智能体。当前第一版提供单 QQ 邮箱、
FastAPI + React、HITL 审批、可选 DeepSeek 草稿、四层记忆和安全日程建议，
并补齐分页搜索、中文状态、可解释执行轨迹、连接测试反馈和日历冲突提示。
日程默认由可重复的本地 MockCalendar 执行，不连接真实第三方日历。

## 技术栈

- Python 3.11+
- FastAPI + Uvicorn
- LangGraph + SQLite Checkpointer
- SQLite 业务仓库
- Pydantic / Pydantic Settings
- tzdata（Windows 时区数据）
- Python IMAP / SMTP / email
- Cryptography Fernet 凭据加密
- React 19 + TypeScript + Vite
- Pytest + FastAPI TestClient

## 系统结构

```text
React + TypeScript
        │ REST /api
        ↓
FastAPI Application
        ↓
MailWorkflowService
   ├── MockMailProvider / QQMailProvider
   ├── MockCalendarProvider
   ├── LangGraph
   │      └── SQLite Checkpointer
   ├── Memory Retrieval / Update
   ├── Calendar Suggestion / HITL
   └── SQLiteRepository
          ├── agent_runs / approval_tasks / memories
          ├── mail_accounts / mail_sync_states
          ├── mail_messages
          └── calendar_approval_tasks / calendar_events
```

## 当前能力

- 未绑定时浏览四类模拟邮件；
- 绑定一个 QQ/foxmail 邮箱并执行无发送连接测试；
- 按 IMAP UID 增量获取未读邮件；
- 按账户、UID 和 Message-ID 去重；
- 收件箱由后端分页返回，支持主题、发件人姓名和邮箱地址搜索及“加载更多”；
- 解析中文主题、纯文本/HTML 正文、线程头和附件元数据；
- 启动 LangGraph 邮件处理；
- 输出 `IGNORE / NOTIFY / DRAFT / ESCALATE`；
- 验证码、安全代码和一次性密码按 `NOTIFY` 处理，不生成草稿或发送审批；
- 结合自动发件地址和邮件头识别系统推送；群发头、邮件列表头或正文明确说明“无需回复”时，普通内容按 `NOTIFY` 处理；付款请求、转账、合同或账号变更等敏感内容仍进入 `ESCALATE` 人工审核，社交账号、英文示例词和防诈骗提醒不会仅因单个词被升级；
- 编辑、批准或拒绝回复草稿；
- 从 SQLite 检查点恢复 HITL；
- 用户修改或反馈形成候选记忆；
- 四类记忆结构化区分：会话、语义、情景、程序；
- 按用户、邮箱账户和联系人隔离并召回历史案例；带联系人的语义偏好只用于该联系人，强相关记忆需达到 `MEMFLOW_MEMORY_MIN_SCORE` 门槛，用户明确创建的通用偏好单独展示；
- Mock 与 DeepSeek 草稿都会应用已确认的强相关记忆和通用偏好；本地模板支持正式/口语语气与来信中已有的日期表达，并在轨迹中记录实际应用的记忆，候选记忆和安全规则不会写入正文；
- 从“请、需要、麻烦、务必、please”等明确请求中提取邮件待办，保留原始截止文字并在可确定时转换为日期；否定请求和普通通知不会生成待办，审批页与执行轨迹都可核对结果；
- 将邮件评为低、普通、高或紧急优先级，并展示风险、紧急措辞、临近截止日期和相关记忆等具体依据；记忆只能提高优先级，不能降低风险或绕过审批；
- 按分类生成结构化处理计划，并从注册表选择最小工具集合；审批页和执行轨迹显示每一步的动作、原因及工具标识，外部发信始终标记为必须人工批准；记忆规则把邮件升级为高风险时会同步修订计划并移除自动草稿步骤；
- 重复反馈自动累积证据并提高候选偏好的置信度；
- 明确新增、编辑、启用、停用和软删除长期记忆；
- 审批草稿展示本次使用的记忆及其来源；
- 从含明确日期和时间的邮件中提取日程建议；
- 日程创建、修改和删除全部先进入独立 HITL 审批；
- 日程审批前可修改标题和时间，批准后才由 CalendarProvider 执行；
- 本地日程在 SQLite 中持久化，服务重启后仍可恢复；
- 直接查询已有日程和空闲时段，不要求审批；
- 月历同时标记已批准日程和待审批建议，并在具体日期提示待审批时间冲突；
- 日程详情显示开始和结束时间；重叠日程会标红并在批准写入前被后端阻止；
- 使用中文标签查看分类、风险、审批原因和状态；
- 执行轨迹展示邮件主题、运行时间、路由原因、使用的记忆、关键节点与最终执行结果；
- 邮箱连接页可执行无发送连接测试，并明确显示成功或失败反馈；
- FastAPI 自动生成 OpenAPI 文档；
- React 开发模式支持热更新；
- React 生产构建可由 FastAPI 同源托管。
- 授权码使用 Fernet 加密，密钥与数据库分离保存；
- 解绑时删除凭据、同步状态和本地邮件副本；
- 断网或认证失败时返回可理解且不包含凭据的错误。
- 可选使用 DeepSeek 根据发件人、来信内容和记忆生成个性化草稿；
- 安全分类始终保留确定性规则，不由外部模型降低高风险等级。

## 目录结构

```text
app/
├── main.py                    # FastAPI 入口、REST API 与错误脱敏边界
├── api_schemas.py             # API 请求 Schema
├── schemas.py                 # 工作流数据 Schema
├── service.py                 # 工作流编排、Provider 与仓库装配
├── demo.py / mock_data.py     # 本地演示与模拟邮件数据
├── graph.py / routing.py      # LangGraph 构建与条件路由
├── nodes.py / state.py        # 工作流节点与共享状态
├── mock_model.py              # 确定性分类与本地草稿
├── risk.py                    # 敏感意图与风险上下文规则
├── tasks.py / priority.py     # 待办截止提取与可解释优先级
├── tool_registry.py           # 工具注册表、处理计划与安全校验
├── deepseek_model.py          # DeepSeek 个性化草稿
├── settings.py                # 环境配置
├── security.py                # 外部错误文本脱敏
├── security_credentials.py    # 授权码 Fernet 加密
├── providers/
│   ├── mail.py                # MailProvider 与 Mock 实现
│   ├── imap_smtp.py           # QQ IMAP/SMTP 与 MIME 解析
│   └── calendar.py            # CalendarProvider 与 Mock 日历
└── persistence/repository.py  # SQLite 业务数据与记忆检索

frontend/
├── src/App.tsx                # 页面切换、数据加载与动作编排
├── src/components/
│   ├── Badge.tsx
│   └── PageGuide.tsx
├── src/pages/
│   ├── AccountPanel.tsx
│   ├── InboxPanel.tsx
│   ├── MailDetailPanel.tsx
│   ├── ApprovalList.tsx
│   ├── CalendarPanel.tsx
│   ├── MemoryPanel.tsx
│   └── TracePanel.tsx
├── src/api.ts / types.ts      # REST 封装与 TypeScript 类型
├── src/styles.css             # 页面样式
├── scripts/ui-smoke.mjs       # Vite SSR 组件冒烟测试
├── scripts/ui-e2e.mjs         # 隔离 Mock 数据的 Chrome 端到端测试
├── vite.config.ts
└── package.json

docs/
├── first_version_review.md / first_version_review_prompt.md
├── second_version_review.md
└── optimization_progress_review.md

scripts/
└── evaluate_quality.py       # 脱敏样本与本地库质量评估

tests/
├── test_api.py                # FastAPI 接口测试
├── test_security.py           # 凭据与错误输出安全边界
└── ...                        # Graph、Provider、持久化与记忆测试
```

## 首次安装

在项目根目录安装 Python 依赖：

```powershell
uv sync
```

安装前端依赖：

```powershell
Set-Location frontend
npm.cmd install
Set-Location ..
```

使用 `npm.cmd` 可以避免部分 Windows PowerShell 环境拦截 `npm.ps1`。

## QQ 邮箱准备与绑定

1. 登录 QQ 邮箱网页版，在“设置 → 账户”中开启 IMAP/SMTP 服务。
2. 按 QQ 邮箱提示生成客户端授权码。授权码不是 QQ 登录密码。
3. 启动后端和前端，进入“邮箱连接”页面。
4. 输入 QQ/foxmail 邮箱地址和客户端授权码，点击“验证并绑定”。
5. 绑定成功后点击“同步未读邮件”。

QQ 官方帮助页：
https://service.mail.qq.com/detail/0/141

连接测试只登录 IMAP 与 SMTP 并执行 NOOP，不会发送邮件。授权码以
Fernet 密文保存在 SQLite 中，密钥单独保存在
`data/credential.key`；整个 `data/` 目录均被 Git 忽略。解绑会删除
账户密文、同步游标和本地邮件副本。

## 可选启用 DeepSeek 草稿

DeepSeek API Key 不要填写到前端，也不要提交到 Git。复制环境变量模板并在
本机编辑：

```powershell
Copy-Item .env.example .env
notepad .env
```

将 `.env` 中下面几项改为：

```dotenv
MEMFLOW_MODEL_PROVIDER=deepseek
MEMFLOW_DEEPSEEK_API_KEY=在这里填写你自己的Key
MEMFLOW_DEEPSEEK_BASE_URL=https://api.deepseek.com
MEMFLOW_DEEPSEEK_MODEL=deepseek-flash
```

保存后完全停止并重新启动 FastAPI。邮箱连接页左下角和账户状态中的模型应从
`MockModel` 变成 `DeepSeek`。DeepSeek 官方接口使用
`POST /chat/completions`；模型名称可以通过环境变量调整：
https://api-docs.deepseek.com/api/create-chat-completion/

启用后，邮件的发件人、主题、正文和检索到的偏好会发送到 DeepSeek API 用于
生成草稿。API Key 只由 FastAPI 后端读取，不进入浏览器、SQLite、运行状态或日志。
如果 DeepSeek 遇到限流、网络超时、内容过滤或异常响应，系统会对可重试错误重试一次，
仍失败时使用本地安全模板继续进入审批中心，并在草稿上方显示不含敏感信息的回退原因。

## 开发模式

打开第一个 PowerShell，运行 FastAPI：

```powershell
uv run uvicorn app.main:app --reload
```

后端地址：

```text
http://127.0.0.1:8000
http://127.0.0.1:8000/docs
```

打开第二个 PowerShell，运行 React：

```powershell
Set-Location frontend
npm.cmd run dev
```

前端地址：

```text
http://localhost:5173
```

Vite 会把 `/api` 请求代理到 `http://127.0.0.1:8000`。

## 本地生产模式

先构建 React：

```powershell
Set-Location frontend
npm.cmd run build
Set-Location ..
```

然后只启动 FastAPI：

```powershell
uv run uvicorn app.main:app
```

FastAPI 会自动托管 `frontend/dist`，访问：

```text
http://127.0.0.1:8000
```

## REST API

| 方法 | 地址 | 用途 |
|---|---|---|
| GET | `/api/health` | 健康检查 |
| GET | `/api/mail/account` | 查看脱敏账户状态 |
| POST | `/api/mail/account` | 验证并绑定 QQ 邮箱 |
| DELETE | `/api/mail/account` | 解绑并删除凭据 |
| POST | `/api/mail/account/test` | 无发送连接测试 |
| POST | `/api/mail/sync` | 增量同步未读邮件 |
| GET | `/api/messages?query=&offset=&limit=` | 按主题或发件人搜索并分页读取收件箱；默认 `offset=0`、`limit=20`，最大 100 |
| POST | `/api/runs` | 启动邮件处理；新建返回 201，复用旧运行返回 200 且 `reused=true` |
| GET | `/api/runs` | 查看运行记录 |
| GET | `/api/runs/{thread_id}` | 查看单次运行 |
| GET | `/api/approvals` | 查看待审批任务 |
| POST | `/api/approvals/{thread_id}/decision` | 批准或拒绝 |
| GET | `/api/memories` | 查看用户记忆 |
| POST | `/api/memories` | 新增明确偏好或规则 |
| PATCH | `/api/memories/{memory_id}` | 编辑、启用或停用记忆 |
| DELETE | `/api/memories/{memory_id}` | 软删除记忆 |
| GET | `/api/calendar/events` | 查询已批准日程 |
| GET | `/api/calendar/free-slots?start=&end=&duration_minutes=` | 查询空闲时段，时长须在 15–480 分钟之间 |
| GET | `/api/calendar/approvals` | 查询待审批日程操作 |
| POST | `/api/calendar/proposals` | 提交日程写操作申请 |
| POST | `/api/calendar/approvals/{task_id}/decision` | 批准或拒绝日程操作 |

`POST /api/runs` 接收 `email_id`，可选 `thread_id` 和 `reprocess`。默认复用该邮件已有运行；`reprocess=true` 会在旧运行完成后新建运行。若仍有待审批任务，明确重新处理返回 409，需先处理原任务。

## 测试与构建

```powershell
uv run pytest
Set-Location frontend
npm.cmd run typecheck
npm.cmd run test:ui
npm.cmd run test:e2e
npm.cmd run build
```

`test:e2e` 会自动启动端口 8011 的 Mock 后端、端口 5174 的 Vite 和无界面
Chrome/Edge，使用操作系统临时目录中的独立数据库。它验证收件箱搜索、启动处理、
编辑并批准草稿、执行轨迹和空闲时段回填；不会读取现有数据库、调用 DeepSeek 或连接
真实邮箱。验证截图写入被 Git 忽略的 `frontend/test-results/`，所有临时进程在结束时关闭。

可运行 `uv run python -m scripts.evaluate_quality` 查看脱敏样本的记忆召回率、误召率和分类结果。传入 `--db <本地 SQLite 副本路径>` 时，脚本只读源库，并通过临时快照输出汇总计数，不打印邮件正文；没有逐封人工标签的真实库汇总不能当作准确率。

## 阶段边界

当前第一版本地 MVP 不包含：

- 网易、Gmail、Outlook 或多邮箱统一收件箱；
- 附件内容下载和解析（只保存名称、类型和大小）；
- 自动发送或绕过 HITL；
- 使用 DeepSeek 自动判断或降低高风险邮件等级；
- PostgreSQL、向量数据库、Celery、Kafka 或 Docker；
- 飞书、钉钉、企业微信、Google 或 Outlook 等真实日历接入；
- 登录注册、多邮箱统一账户体系和跨设备同步；
- 正式评估集、线上监控和生产部署。

当前版本使用 SQLite 中的结构化字段和轻量主题匹配检索记忆，不引入向量数据库。MockCalendar 通过统一
`CalendarProvider` 接口隔离，后续接入真实日历时可以替换 Provider，而无需
绕过现有 HITL 安全边界。当前版本适合单用户、单 QQ 邮箱、本机单进程运行；没有登录鉴权或多进程并发协调，不能直接暴露为公共服务。

代码级验收与离线测试不需要真实授权码。最终的真实 QQ 联调验收需要用户
在本机页面中自行输入授权码；授权码不应粘贴到聊天、源码或 Git 提交中。

## 开发日志

重要变更追加到 `DEVELOPMENT_LOG.md`。时间统一使用北京时间
（Asia/Shanghai，UTC+8），历史记录只追加、不覆盖。
