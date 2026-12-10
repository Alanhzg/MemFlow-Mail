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

### 日历

![MemFlow Mail 日历](docs/assets/calendar.png)

### 执行轨迹

![MemFlow Mail 执行轨迹](docs/assets/trace.png)

## 当前能力

### 邮件工作台

- 支持绑定 QQ/Foxmail 与网易 163/126/yeah.net 邮箱。客户端授权码在本地加密保存，可在已保存账号间切换。
- 分阶段测试 IMAP 与 SMTP 连接，不发送测试邮件。
- 按 IMAP UID 增量同步未读邮件，并按账户、UID 和 Message-ID 去重。
- 分页搜索主题、发件人姓名和邮箱地址。
- 解析纯文本、HTML 正文、线程头和附件元数据。
- 未绑定邮箱时自动使用 4 封 Mock 邮件，方便直接体验。

### 邮件智能处理

- 将邮件分类为 `IGNORE`、`NOTIFY`、`DRAFT` 或 `ESCALATE`。
- 草稿标注「本稿依据」：列出实际引用的记忆（含命中原因）与本地资料。
  记忆由模型主动回报，可标为已引用；文档只用正文命中词判断，
  未体现时如实标注「已提供给模型参考，正文未体现」，不虚报依据。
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
flowchart TB
    A[接收邮件] --> B[理解与评估<br/>分类 · 待办 · 优先级]
    B --> C[检索记忆<br/>生成回复或日程建议]
    C --> D{人工审批}
    D -->|批准| E[执行外部操作<br/>发送邮件或写入日历]
    D -->|拒绝| F[停止外部操作]
    E --> G[记录结果<br/>更新轨迹与候选记忆]
    F --> G

    classDef input fill:#eef5ff,stroke:#2563eb,color:#172033,stroke-width:1.5px;
    classDef process fill:#f8fafc,stroke:#94a3b8,color:#172033;
    classDef gate fill:#fff7e6,stroke:#d97706,color:#7c3f00,stroke-width:1.5px;
    classDef success fill:#ecfdf5,stroke:#16a34a,color:#14532d;
    classDef stop fill:#fff1f2,stroke:#e11d48,color:#881337;

    class A input;
    class B,C,G process;
    class D gate;
    class E success;
    class F stop;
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
       +-- Mock / QQ / 网易 MailProvider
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

### 可选能力：链路追踪

项目内置 OpenTelemetry 追踪，但**默认关闭**，且不作为当前阶段的能力卖点。

原因：本应用是单进程、单用户的本地工作台，节点级耗时（`trace_events[].elapsed_ms`）
已足以定位瓶颈。OpenTelemetry 的价值在于跨服务追踪，本场景享受不到。
保留它是为将来拆分为多进程时留一个扩展点——关闭时不初始化 exporter、不开网络连接，
因此没有额外开销。详见 `docs/benchmarks/tracing_v1.0.md`。

## 快速启动（Windows PowerShell）

以下命令都从仓库根目录 `MemFlow Mail` 执行。启动后端和前端需要两个 PowerShell 终端同时保持运行。

### 1. 安装依赖（首次运行）

先安装 Python 3.11+、[uv](https://docs.astral.sh/uv/) 和 Node.js，然后在仓库根目录运行：

```powershell
uv sync
Set-Location frontend
npm.cmd install
Set-Location ..
```

### 2. 安全体验模式（推荐首次体验）

此模式使用 Mock 模型、独立数据库和独立加密密钥，不读取默认业务数据库；启动时不会主动连接真实邮箱或 DeepSeek。体验期间请勿在页面绑定真实邮箱。

**终端 A：在仓库根目录启动后端。**

```powershell
Set-Location "D:\LibProjects\MemFlow Mail"
$env:MEMFLOW_MODEL_PROVIDER = "mock"
$env:MEMFLOW_DB_PATH = "data/experience.sqlite3"
$env:MEMFLOW_CREDENTIAL_KEY_PATH = "data/experience-credential.key"
uv run uvicorn app.main:app --host 127.0.0.1 --port 8011
```

看到 `Uvicorn running on http://127.0.0.1:8011` 后，让终端 A 保持运行。可在浏览器打开后端文档检查接口：<http://127.0.0.1:8011/docs>。

**终端 B：启动前端开发服务器。**

```powershell
Set-Location "D:\LibProjects\MemFlow Mail\frontend"
$env:VITE_API_TARGET = "http://127.0.0.1:8011"
npm.cmd run dev -- --host 127.0.0.1 --port 5174 --strictPort
```

看到 `Local: http://127.0.0.1:5174/` 后，打开 <http://127.0.0.1:5174>。收件箱默认有 4 封模拟邮件，可按“收件箱 → 选择邮件 → 开始处理 → 审批中心 → 执行轨迹 → 日历”体验完整流程。演示数据会保存在 `data/experience.sqlite3`，关闭服务不会清除。

结束体验时，在终端 A、B 分别按 `Ctrl+C`。两个终端里设置的环境变量只在该终端会话有效。

### 3. 普通开发模式

普通开发模式使用默认端口：后端 `8000`、前端 `5173`。它从项目根目录的 `.env` 和默认数据库 `data/memflow_mail.sqlite3` 读取配置；如果已有本地邮箱凭据或 DeepSeek 配置，处理时会使用这些配置。

**终端 A：**

```powershell
Set-Location "D:\LibProjects\MemFlow Mail"
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**终端 B：**

```powershell
Set-Location "D:\LibProjects\MemFlow Mail\frontend"
npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

打开 <http://127.0.0.1:5173>。Vite 会把 `/api` 请求转发到 <http://127.0.0.1:8000>。API 文档地址是 <http://127.0.0.1:8000/docs>。默认模型为 Mock；要连接真实邮箱，请在页面“邮箱连接”中绑定账号并同步邮件。

### 常见情况

- PowerShell 中请用 `npm.cmd`，避免执行策略拦截 `npm.ps1`。
- 如果看到端口被占用，先在之前启动服务的终端按 `Ctrl+C`；确认旧服务已退出后再启动，或为前后端选择另一组端口，并同步设置 `VITE_API_TARGET`。
- 如果前端能打开但 API 报网络错误，确认后端仍在运行，并检查 `VITE_API_TARGET` 的端口和后端启动端口一致。
- `--reload` 仅用于后端开发；演示模式可以省略。

## 连接邮箱（QQ、网易）

仅在普通开发模式下进行真实邮箱联调；请不要在安全体验模式绑定真实邮箱。

1. 在邮箱网页版设置中开启 IMAP/SMTP 服务并生成客户端授权码。
2. 在“邮箱连接”页选择 QQ 或网易邮箱，输入地址和客户端授权码并验证。
3. 连接成功后可在“切换邮箱”中选择已保存的 QQ/网易账号，无需再次输入授权码。授权码使用本地凭据密钥加密后保存在 SQLite；点击“解绑并删除凭据”才会删除对应账号和本地邮件副本。
4. 每种服务商当前保存一个账号；如需更换同一服务商的邮箱，重新绑定会替换该服务商之前保存的账号。

连接成功后点击“同步未读邮件”。网易个人邮箱使用 SSL IMAP/SMTP；企业邮箱暂不支持自动配置。连接测试不会发送测试邮件。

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
| `MEMFLOW_DEEPSEEK_PRICE_INPUT_PER_1M` | `0` | 输入 Token 单价（元/百万），0 表示未配置 |
| `MEMFLOW_DEEPSEEK_PRICE_OUTPUT_PER_1M` | `0` | 输出 Token 单价（元/百万），0 表示未配置 |
| `MEMFLOW_MEMORY_MIN_SCORE` | `1.25` | 强相关记忆最低分 |
| `MEMFLOW_TIMEZONE` | `Asia/Shanghai` | 待办与日程的时间解析基准 |
| `MEMFLOW_OTEL_ENABLED` | `false` | 是否启用链路追踪（默认关闭，关闭时零开销） |
| `MEMFLOW_OTEL_ENDPOINT` | `http://127.0.0.1:4317` | OTLP gRPC 导出地址 |
| `MEMFLOW_OTEL_SAMPLE_RATIO` | `1.0` | 采样率 |
| `MEMFLOW_CORS_METHODS` | `GET,POST,PATCH,DELETE` | 允许跨域的 HTTP 方法 |
| `MEMFLOW_CORS_ORIGINS` | 本地 5173 地址 | 允许的前端来源 |

完整模板见 [`.env.example`](.env.example)。

## 测试与构建

提交前推荐跑一次一键校验，等同于 CI 的 Windows 流程：

```powershell
# 静态检查 + 后端测试 + 类型检查 + 生产构建（约 30 秒）
powershell -ExecutionPolicy Bypass -File scripts/verify.ps1

# 额外运行浏览器冒烟与端到端测试（需要本机 Chrome 或 Edge）
powershell -ExecutionPolicy Bypass -File scripts/verify.ps1 -Full
```

也可以分开执行：

```powershell
uv run ruff check app tests scripts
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
| 系统 | `GET /api/health`、`GET /api/summary`（侧边栏待办计数） |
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
scripts/verify.ps1           一键校验（-Full 含浏览器测试）
scripts/clean_data.ps1       清理 data/ 下的测试与演示残留（默认预览）
docs/                        检查报告、优化记录与 README 图片
DEVELOPMENT_LOG.md           按时间追加的开发日志
```

## 当前边界

当前版本定位为单用户、本机单进程原型：

- 支持 QQ/Foxmail 和网易个人邮箱的本地加密凭据接入，且可在已保存账户间切换。
- 附件只保存名称、类型和大小，不下载或解析内容。
- 日历使用本地 Mock Provider，没有连接飞书、Google 或 Outlook。
- 没有登录注册、多用户隔离、跨设备同步和生产监控。
- 没有 PostgreSQL、向量数据库、任务队列或 Docker 部署。
- 记忆使用 SQLite 结构化字段和轻量主题匹配。
- 不应将当前服务直接暴露为公共互联网服务。

真实邮箱联调需要用户在本机配置 QQ 或网易客户端授权码。请勿将授权码、API Key、真实邮件正文或本地数据库提交到仓库。

## 开发记录

- [开发日志](DEVELOPMENT_LOG.md)
- [第一版检查报告](docs/first_version_review.md)
- [第二次检查报告](docs/second_version_review.md)
- [优化进度复查](docs/optimization_progress_review.md)
