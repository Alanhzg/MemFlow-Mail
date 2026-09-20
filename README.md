# MemFlow Mail（阶段1：Windows 单机 MVP）

本仓库当前实现开发路线中的阶段1。系统只使用合成邮件、确定性 `MockModel`、
Mock Mail Provider、SQLite 和 Streamlit，不连接真实邮箱或外部模型 API。

## 已实现能力

- 从模拟收件箱选择邮件并启动 LangGraph；
- 输出 `IGNORE`、`NOTIFY`、`DRAFT`、`ESCALATE` 四种处置类型；
- 为 `DRAFT` 邮件检索模拟记忆并生成草稿；
- 在发送前使用 HITL 暂停，支持批准、编辑、拒绝和反馈；
- 通过相同 `thread_id` 从 SQLite 检查点恢复；
- 只在批准后调用 Mock Mail Provider，并使用幂等键；
- 将运行、审批任务和候选偏好记忆保存到 SQLite；
- 在应用重启后继续查看任务、记忆、状态和执行轨迹；
- 提供五个简单 Streamlit 页面，不包含正式产品前端。

## 目录结构

```text
app/
├── demo.py                 # 阶段0兼容演示入口
├── streamlit_app.py        # 阶段1本地工作台
├── service.py              # 协调 Provider、LangGraph 与 SQLite
├── settings.py             # 环境变量和本地配置
├── state.py                # MailAgentState
├── schemas.py              # 分类、草稿和审批数据校验
├── mock_model.py           # 可重复的中英文规则 MockModel
├── mock_data.py            # 四类模拟邮件与初始记忆
├── routing.py              # 分类条件路由
├── nodes.py                # LangGraph 节点
├── graph.py                # 图构建与边
├── providers/
│   └── mail.py             # MailProvider 接口与 Mock 实现
├── persistence/
│   └── repository.py       # 运行、审批、记忆的 SQLite 仓库
└── security.py             # 日志文本脱敏工具
tests/                      # 单元和集成测试
.env.example                # 无密钥的配置示例
DEVELOPMENT_LOG.md          # 北京时间开发日志
```

## 工作流

`DRAFT` 完整路径：

```text
START → parse_email → triage_email → retrieve_memory → draft_reply
      → review_action (interrupt) → execute_mock_action → update_memory → END
```

其他路由：

- `IGNORE / NOTIFY`：直接进入 `update_memory` 并结束；
- `ESCALATE`：进入人工审批，但不会执行模拟邮件发送。

## SQLite 数据

默认数据库是 `data/memflow_mail.sqlite3`，可以通过 `.env` 修改：

```powershell
Copy-Item .env.example .env
```

业务表包括：

- `agent_runs`：每次处理的最终可展示状态；
- `approval_tasks`：待审批和已审批任务；
- `memories`：初始偏好及用户修改形成的候选记忆。

LangGraph 还会在同一数据库中维护自己的检查点表。`data/` 已加入
`.gitignore`，不会误提交本地运行数据。

## Windows PowerShell 安装与运行

推荐使用 `uv`：

```powershell
uv sync
uv run streamlit run app/streamlit_app.py
```

浏览器打开终端显示的本地地址，通常为：

```text
http://localhost:8501
```

运行阶段0命令行演示：

```powershell
uv run python -m app.demo
```

运行全部测试：

```powershell
uv run pytest
```

如使用系统 Python 3.11+：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e . pytest
python -m streamlit run app/streamlit_app.py
python -m pytest
```

## 页面操作顺序

1. 在“模拟收件箱”选择邮件；
2. 在“邮件详情”启动 Agent；
3. `DRAFT` 或 `ESCALATE` 会出现在“审批中心”；
4. 可编辑草稿后批准，或填写反馈并拒绝；
5. 在“记忆”查看候选偏好；
6. 在“执行轨迹”查看节点、分类、风险和结构化状态。

## 安全边界

- 阶段1没有真实邮箱凭据，也不会执行真实发送；
- `.env` 和 `data/` 不提交到 Git；
- 应用代码不记录邮件正文、邮箱地址、密码或 Token 到日志；
- `security.redact_sensitive()` 用于未来确需记录错误文本时的脱敏；
- 所有模拟发送必须经过审批，并携带 `thread_id` 派生的幂等键。

## 开发日志约定

重要的功能、测试、依赖或文档变更应追加到 `DEVELOPMENT_LOG.md`。时间统一使用
北京时间（Asia/Shanghai，UTC+8），历史记录只追加、不覆盖。

