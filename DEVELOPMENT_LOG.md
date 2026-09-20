# MemFlow Mail 开发日志

本日志记录项目的重要开发变更。所有时间均使用北京时间
（Asia/Shanghai，UTC+8），历史记录只追加，不覆盖。

## 2026-09-20 15:30:45 +08:00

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
