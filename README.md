# MemFlow Mail

> 一个本地优先、人工可控的个人邮件智能工作台。

MemFlow Mail 使用 FastAPI、React 和 LangGraph，把邮件同步、分类、待办提取、草稿生成、长期记忆、人工审批、日程建议与执行审计放在同一个工作台中。任何对外发送和日历写入都必须经过人工确认。

![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-149ECA?logo=react&logoColor=white)
![Version](https://img.shields.io/badge/version-0.6.0-2563EB)
![Status](https://img.shields.io/badge/status-local%20prototype-475569)

## 界面预览

### 收件箱

邮件列表与正文预览同屏，支持搜索、真实状态汇总和直接启动智能处理。

![MemFlow Mail 收件箱](docs/assets/inbox.png)

### 审批中心

集中核对 AI 提取的待办、回复草稿、处理计划、原始邮件和记忆依据，再决定发送或拒绝。

![MemFlow Mail 审批中心](docs/assets/approval.png)

<details>
<summary><strong>查看更多界面：日历与执行轨迹</strong></summary>

#### 日历

![MemFlow Mail 日历](docs/assets/calendar.png)

#### 执行轨迹

![MemFlow Mail 执行轨迹](docs/assets/trace.png)

</details>

## 当前能力

### 邮件工作台

- 绑定一个 QQ 或 Foxmail 邮箱，授权码在本地加密保存。
- 分阶段测试 IMAP 与 SMTP 连接，不发送测试邮件。
- 按 IMAP UID 增量同步未读邮件，并按账户、UID 和 Message-ID 去重。
- 分页搜索主题、发件人姓名和邮箱地址。
- 解析纯文本、HTML 正文、线程头和附件元数据。
- 未绑定邮箱时自动使用 4 封 Mock 邮件，方便直接体验。

### 邮件智能处理

- 将邮件分类为 `IGNORE`、`NOTIFY`、`DRAFT` 或 `ESCALATE`。
- 从明确请求中提取待办和截止时间，忽略否定请求与普通通知。
- 评估低、普通、高、紧急四级优先级，并展示判断依据。
- 根据分类生成结构化处理计划，从工具注册表选择最小工具集合。
- 使用本地确定性模板或可选 DeepSeek 生成回复草稿。
- DeepSeek 限流、超时、内容过滤或响应异常时，自动回退到本地安全草稿。

### 人工审批与安全边界

- 所有邮件发送都必须经过 HITL 人工审批。
- 支持在审批前编辑草稿、批准发送或拒绝发送。
- 付款、账号、合同、转账等敏感邮件强制进入人工处理。
- 验证码、一次性密码、群发和无需回复邮件不会误生成普通回复。
- 安全分类使用确定性规则，外部模型不能降低风险等级或绕过审批。
- LangGraph SQLite Checkpointer 支持服务重启后恢复待审批流程。

### 长期记忆

- 支持会话、语义、情景、程序四类记忆。
- 记忆按用户、邮箱账户和联系人隔离。
- 区分强相关记忆、通用偏好和系统背景规则。
- 编辑草稿或提交反馈可形成候选记忆；重复证据会提高置信度。
- 支持新增、编辑、启用、停用和软删除长期记忆。
- 草稿和执行轨迹会说明实际使用了哪些记忆。

### 日历与时间安排

- 从包含明确日期和时间的邮件中识别日程建议。
- 创建、修改和删除日程均先进入独立人工审批。
- 月历同时展示已批准日程和待审批建议。
- 检测时间冲突，并在写入前阻止重叠日程。
- 支持查询 15-480 分钟的空闲时段并回填新建申请。
- 当前使用本地 `MockCalendarProvider`，尚未连接第三方日历。

### 可解释执行轨迹

- 展示邮件路由原因、优先级、待办、记忆依据和最终结果。
- 以真实执行节点为主时间线，工具计划默认折叠按需查看。
- 保留完整结构化状态供开发调试，不展示模型隐藏思维链。

## 工作流程

```mermaid
flowchart LR
    A[同步或选择邮件] --> B[解析与安全分类]
    B --> C[提取待办和截止时间]
    C --> D[制定工具计划]
    D --> E[检索相关记忆]
    E --> F[应用安全规则]
    F --> G[评估优先级和日程]
    G --> H[生成回复草稿]
    H --> I{人工审批}
    I -->|批准| J[发送邮件]
    I -->|拒绝| K[停止发送]
    J --> L[更新执行记录和候选记忆]
    K --> L
```

## 技术架构

```text
React 19 + TypeScript + Vite
              | REST /api
              v
FastAPI + Pydantic
              |
      MailWorkflowService
       +-- LangGraph workflow
       |     +-- SQLite Checkpointer
       +-- Mock / QQ MailProvider
       +-- Mock CalendarProvider
       +-- Mock / DeepSeek Model
       +-- Memory retrieval and rules
       +-- SQLiteRepository
             +-- messages and accounts
             +-- runs and approvals
             +-- memories
             +-- calendar events
```

主要技术：

- Python 3.11+、FastAPI、Uvicorn、Pydantic
- LangGraph、SQLite Checkpointer、SQLite
- Python IMAP / SMTP / email、Cryptography Fernet
- React 19、TypeScript、Vite
- Pytest、FastAPI TestClient、Chrome DevTools Protocol E2E

## 快速开始

### 1. 安装依赖

需要先安装 Python 3.11+、[uv](https://docs.astral.sh/uv/) 和 Node.js。

```powershell
uv sync

Set-Location frontend
npm.cmd install
Set-Location ..
```

### 2. 启动后端

```powershell
uv run uvicorn app.main:app --reload
```

- API：<http://127.0.0.1:8000>
- OpenAPI：<http://127.0.0.1:8000/docs>

### 3. 启动前端

打开另一个 PowerShell：

```powershell
Set-Location frontend
npm.cmd run dev
```

访问 <http://localhost:5173>。未绑定邮箱时可以直接使用 Mock 邮件体验完整处理流程。

## 连接 QQ 邮箱

1. 在 QQ 邮箱网页版开启 IMAP/SMTP 服务。
2. 按 QQ 邮箱提示生成客户端授权码，授权码不是登录密码。
3. 打开 MemFlow Mail 的"邮箱连接"页面。
4. 输入 QQ/Foxmail 地址和授权码，点击"验证并绑定"。
5. 连接测试成功后点击"同步未读邮件"。

授权码使用 Fernet 加密后保存在 SQLite，密钥单独存放在 `data/credential.key`。整个 `data/` 目录不会提交到 Git。解绑会删除本地凭据、同步游标和邮件副本。

## 可选启用 DeepSeek

复制环境变量模板：

```powershell
Copy-Item .env.example .env
notepad .env
```

设置：

```dotenv
MEMFLOW_MODEL_PROVIDER=deepseek
MEMFLOW_DEEPSEEK_API_KEY=你的_API_Key
MEMFLOW_DEEPSEEK_BASE_URL=https://api.deepseek.com
MEMFLOW_DEEPSEEK_MODEL=deepseek-flash
```

保存后完全重启 FastAPI。API Key 只由后端读取，不进入浏览器、SQLite、运行状态或日志。启用后，邮件内容与检索到的偏好会发送给 DeepSeek 用于生成草稿。

## 主要配置

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `MEMFLOW_DB_PATH` | `data/memflow_mail.sqlite3` | SQLite 数据库路径 |
| `MEMFLOW_CREDENTIAL_KEY_PATH` | `data/credential.key` | 本地凭据加密密钥 |
| `MEMFLOW_MODEL_PROVIDER` | `mock` | `mock` 或 `deepseek` |
| `MEMFLOW_DEEPSEEK_API_KEY` | 空 | DeepSeek API Key |
| `MEMFLOW_DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | DeepSeek API 地址 |
| `MEMFLOW_DEEPSEEK_MODEL` | `deepseek-flash` | 草稿模型名称 |
| `MEMFLOW_DEEPSEEK_TIMEOUT_SECONDS` | `45` | 请求超时秒数 |
| `MEMFLOW_MEMORY_MIN_SCORE` | `1.25` | 强相关记忆最低分 |
| `MEMFLOW_CORS_ORIGINS` | 本地 5173 地址 | 允许的前端来源 |

完整模板见 [`.env.example`](.env.example)。

## 测试与构建

```powershell
uv run pytest

Set-Location frontend
npm.cmd run typecheck
npm.cmd run test:ui
npm.cmd run test:e2e
npm.cmd run build
```

`test:e2e` 会自动启动隔离的 Mock 后端、Vite 和无界面 Chrome/Edge，覆盖：

- 收件箱搜索与邮件处理
- 草稿编辑、人工审批和发送
- 执行轨迹展示
- 空闲时段查询和日程回填
- 浏览器控制台、网络失败和 HTTP 错误检查

测试不会读取现有数据库、调用 DeepSeek 或连接真实邮箱。

## 本地生产模式

```powershell
Set-Location frontend
npm.cmd run build
Set-Location ..

uv run uvicorn app.main:app
```

FastAPI 会托管 `frontend/dist`，访问 <http://127.0.0.1:8000>。

## 主要 API

| 模块 | 接口 |
|---|---|
| 系统 | `GET /api/health` |
| 邮箱 | `GET/POST/DELETE /api/mail/account`、`POST /api/mail/account/test`、`POST /api/mail/sync` |
| 邮件 | `GET /api/messages` |
| 工作流 | `POST /api/runs`、`GET /api/runs`、`GET /api/runs/{thread_id}` |
| 审批 | `GET /api/approvals`、`POST /api/approvals/{thread_id}/decision` |
| 记忆 | `GET/POST /api/memories`、`PATCH/DELETE /api/memories/{memory_id}` |
| 日历 | `GET /api/calendar/events`、`GET /api/calendar/free-slots`、`POST /api/calendar/proposals` |
| 日历审批 | `GET /api/calendar/approvals`、`POST /api/calendar/approvals/{task_id}/decision` |

具体请求和响应结构以运行时 OpenAPI 文档为准。

## 项目结构

```text
app/                         FastAPI、LangGraph、Provider 与持久化
frontend/src/                React 页面、组件、API 封装与样式
frontend/scripts/            UI 冒烟和浏览器端到端测试
tests/                       后端与工作流测试
scripts/evaluate_quality.py  脱敏质量评估工具
docs/                        检查报告、优化记录与 README 图片
DEVELOPMENT_LOG.md           按时间追加的开发日志
```

## 当前边界

当前版本定位为单用户、本机单进程原型：

- 只提供 QQ/Foxmail 单邮箱接入。
- 附件只保存名称、类型和大小，不下载或解析内容。
- 日历使用本地 Mock Provider，没有连接飞书、Google 或 Outlook。
- 没有登录注册、多用户隔离、跨设备同步和生产监控。
- 没有 PostgreSQL、向量数据库、任务队列或 Docker 部署。
- 记忆使用 SQLite 结构化字段和轻量主题匹配。
- 不应将当前服务直接暴露为公共互联网服务。

真实 QQ 联调需要用户在本机页面输入授权码。请勿将授权码、API Key、真实邮件正文或本地数据库提交到仓库。

## 分支与提交约定

- `main` 是当前完整版本和默认开发基线。
- `feature/*` 是早期阶段开发分支，相关成果已经合入 `main`。
- 提交信息使用 Conventional Commits 风格：
  - `feat:` 新功能或明显的产品能力升级
  - `fix:` 缺陷修复
  - `docs:` 只修改文档
  - `refactor:` 不改变外部行为的代码重构
  - `test:` 测试相关修改
  - `style:` 代码格式或纯视觉调整
  - `chore:` 工程配置、依赖或维护任务

GitHub 文件列表右侧显示的是"最后一次修改该文件或目录的提交信息"，因此同一页面上会同时看到多个不同的 `feat:` 或 `fix:`；它们不是多个正在运行的版本。

## 开发记录

- [开发日志](DEVELOPMENT_LOG.md)
- [第一版检查报告](docs/first_version_review.md)
- [第二次检查报告](docs/second_version_review.md)
- [优化进度复查](docs/optimization_progress_review.md)
