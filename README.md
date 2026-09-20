# MemFlow Mail（阶段1：FastAPI + React 单机 MVP）

MemFlow Mail 是一个基于 LangGraph 的个人邮件智能体。本分支是阶段1的技术栈升级：
使用 FastAPI 提供 REST API，使用 React + TypeScript + Vite 提供前端工作台。
系统仍然只处理合成邮件，不连接真实邮箱或外部模型 API。

## 技术栈

- Python 3.11+
- FastAPI + Uvicorn
- LangGraph + SQLite Checkpointer
- SQLite 业务仓库
- Pydantic / Pydantic Settings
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
   ├── MockMailProvider
   ├── LangGraph
   │      └── SQLite Checkpointer
   └── SQLiteRepository
          ├── agent_runs
          ├── approval_tasks
          └── memories
```

## 当前能力

- 浏览四类模拟邮件；
- 启动 LangGraph 邮件处理；
- 输出 `IGNORE / NOTIFY / DRAFT / ESCALATE`；
- 编辑、批准或拒绝回复草稿；
- 从 SQLite 检查点恢复 HITL；
- 用户修改或反馈形成候选记忆；
- 查看结构化执行轨迹；
- FastAPI 自动生成 OpenAPI 文档；
- React 开发模式支持热更新；
- React 生产构建可由 FastAPI 同源托管。

## 目录结构

```text
app/
├── main.py                 # FastAPI 入口与 REST API
├── api_schemas.py          # API 请求 Schema
├── service.py              # 工作流应用服务
├── graph.py                # LangGraph 构建
├── nodes.py                # 图节点
├── state.py                # MailAgentState
├── schemas.py              # 模型与审批 Schema
├── providers/mail.py       # MailProvider 与 Mock 实现
└── persistence/repository.py

frontend/
├── src/App.tsx             # React 工作台
├── src/api.ts              # FastAPI 请求封装
├── src/types.ts            # TypeScript 数据类型
├── src/styles.css          # 页面样式
├── vite.config.ts          # 开发代理和构建配置
└── package.json

tests/
├── test_api.py             # FastAPI 接口测试
└── ...                     # Graph、Provider、持久化等测试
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
| GET | `/api/messages` | 模拟收件箱 |
| POST | `/api/runs` | 启动邮件处理 |
| GET | `/api/runs` | 查看运行记录 |
| GET | `/api/runs/{thread_id}` | 查看单次运行 |
| GET | `/api/approvals` | 查看待审批任务 |
| POST | `/api/approvals/{thread_id}/decision` | 批准或拒绝 |
| GET | `/api/memories` | 查看用户记忆 |

## 测试与构建

```powershell
uv run pytest
Set-Location frontend
npm.cmd run build
```

## 阶段边界

这仍然是阶段1，不包含：

- 真实邮箱连接；
- 真实邮件发送；
- OAuth 或邮箱授权码；
- PostgreSQL、向量数据库、Celery、Kafka 或 Docker；
- 阶段4定义的正式生产前端。

## 开发日志

重要变更追加到 `DEVELOPMENT_LOG.md`。时间统一使用北京时间
（Asia/Shanghai，UTC+8），历史记录只追加、不覆盖。

