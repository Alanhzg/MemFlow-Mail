# MemFlow Mail 优化进度复核报告（阶段 A–D 交付核对）

> 复核时间：2026-09-22 17:59（Asia/Shanghai）
> 复核对象：`main` 分支 HEAD `61c932e`（`chore: remove source code comments`），工作区干净
> 复核依据：`docs/first_version_review.md`（18 个问题 + 阶段 A–D 验收条件 + §11 测试建议 + §12 下一版本清单）、`DEVELOPMENT_LOG.md` 各阶段记录、`20260920_MemFlow_Mail实施落地与开发路线_v1.0.md`
> 复核方式：实际运行后端测试与前端检查 → 逐条读代码取证 → 按阶段验收条件对照 → 对可疑结论用 `git worktree` 回到阶段提交复现
> 报告位置：`docs/optimization_progress_review.md`

---

## 1. 复核结论速览

| 维度 | 结果 |
|---|---|
| 原始 18 个问题 | **17 项已解决，1 项部分解决**（P2-8 README 目录树仍有缺口） |
| 阶段 A / B / C 验收条件 | **达标**（有代码与专项测试） |
| 阶段 D 验收条件 | **功能达标，流程未达标**：D 要求的"人工走查并记录截图"没有执行；D 日志明确写了"当前会话没有可用浏览器实例，未执行自动点击和截图验收" |
| 后端测试 | **87 项：86 通过 / 1 失败**（`tests/test_stage2_qq.py::test_connection_check_does_not_change_last_sync_time`） |
| 前端检查 | `npm run typecheck` 通过；`npm run test:ui` 通过；`npm run build` 通过（27 modules） |
| 本轮新发现问题 | 1 项必须立刻修（N1：测试红灯，且阶段 C/D 日志中"全部通过"不可复现），2 项影响后续维护（N2、N3），其余为轻度 |

**一句话结论**：第一版复盘点出的问题基本都真的改掉了，且有代码与测试为证；但"测试全绿"这个前提目前不成立——有一条测试自阶段 D 起就是红的，且阶段 D 的界面验收实际没有执行。

---

## 2. 原始 18 个问题逐条核对

| 编号 | 原始问题 | 现状 | 代码证据 | 测试证据 |
|---|---|---|---|---|
| P1-1 | 同一 `thread_id` 重复启动污染运行状态 | ✅ 已解决 | `app/service.py:367-379` 已有运行直接复用；同 id 用于另一封邮件抛 `RunConflictError`→409（`app/main.py:164-167`） | `test_duplicate_start_is_idempotent_per_thread_and_email`、`test_thread_id_cannot_be_reused_for_another_email`、`test_concurrent_starts_create_one_pending_approval` |
| P1-2 | 同一封邮件可被无限重复处理 | ✅ 已解决 | `app/service.py:381-395`：先查 `pending_approval` 复用，再查"最近一次运行"返回；只有显式 `reprocess=True` 才新建；`_start_lock` 串行化（`service.py:367`） | `test_completed_email_requires_explicit_reprocess`、`test_concurrent_starts_create_one_pending_approval` |
| P1-3 | 审批页看不到原始邮件正文 | ✅ 已解决 | 审批请求内嵌 `original_email`（`app/nodes.py:245-250`）；旧任务由 `app/service.py:335-348` 从运行状态回填；界面 `frontend/src/pages/ApprovalList.tsx:21-26` 展示发件人/主题/正文 | `test_approval_includes_original_email_context` |
| P1-4 | 收件箱一次性渲染全部邮件 | ✅ 已解决 | 后端分页+搜索 `app/main.py:142-151`、`app/service.py:222-251`、`repository.list_mail_messages` 返回 `{items,total,offset,limit,has_more}`；前端首屏 12 封 + 搜索 + 加载更多（`frontend/src/App.tsx:191-220`、`pages/InboxPanel.tsx:31-44`） | `test_messages_support_search_and_pagination` |
| P1-5 | 记忆检索无相关性阈值、证据夸大 | ✅ 已解决 | `repository.search_memories`（`repository.py:941-1038`）：只取 `status='active'`；同联系人/相关主题门槛 + 最低分 **1.25**；输出 `contact_match`、`match_reason`、`evidence_group`；程序规则单列 `background_rule` | `test_retrieval_excludes_irrelevant_contact_and_candidate`、`test_procedural_memory_is_returned_as_background_rule` |
| P1-6 | ESCALATE 路径不检索记忆 | ✅ 已解决 | `app/routing.py:9-14`：`DRAFT` 与 `ESCALATE` 都进 `retrieve_memory`；`app/graph.py:52-68` 新增 `apply_memory_rules` 后再分叉 | `test_escalate_path_retrieves_memory_evidence` |
| P2-1 | 枚举英文直出 | ✅ 已解决 | `frontend/src/labels.ts`（分类/风险/状态/原因码/节点全中文映射，英文保留在 `title`）；`ApprovalList.tsx:20,28`、`TracePanel.tsx:39-49` 使用 | `npm run test:ui` 覆盖"中文标签" |
| P2-2 | 轨迹页信息量过低 | ✅ 已解决 | `pages/TracePanel.tsx:39-50`：运行下拉为"主题 · 时间"，概览含邮件主题/发件人/运行时间/路由原因/最终执行，另有记忆列表与节点时间线 | `test:ui` 覆盖"可解释轨迹" |
| P2-3 | 前端无"连接测试"入口 | ✅ 已解决 | `App.tsx:222-235` `testQQ` + `pages/AccountPanel.tsx:20-22` 测试中/成功/失败反馈；后端 `POST /api/mail/account/test` 不写同步时间（`service.py:184-189`） | `test:ui` 覆盖"连接反馈"；后端 `test_qq_connection_test_does_not_send_and_reply_keeps_thread_headers` |
| P2-4 | 节点异常直接 500 | ✅ 已解决 | `app/main.py:156-169`：`KeyError→404`、`RunConflictError→409`、`ValueError→422`、`ModelProviderError→502`；审批与日历同样分层（`main.py:198-203,293-298`） | `test_node_input_value_error_returns_422`、`test_unknown_message_returns_404`、`test_approval_cannot_be_decided_twice_via_api` |
| P2-5 | 会话记忆永不召回、命名不符 | ✅ 已解决（明确定义为审计） | `search_memories` 的 SQL 只取 `semantic/episodic/procedural`（`repository.py:963`）；界面改名"运行审计"（`pages/MemoryPanel.tsx:24`）并在列表页写明"永不参与召回" | `test_session_memory_is_audit_only_and_never_recalled` |
| P2-6 | `rule_code` 无人消费 | ✅ 已解决 | 新增规则节点 `app/nodes.py:77-111`：只允许把分类**提升**为 `ESCALATE/high`，命中项写入 `applied_rules` 并进入审批原因码（`nodes.py:232-238`） | `test_procedural_rule_can_elevate_risk_inside_graph` |
| P2-7 | `redact_sensitive` 死代码 | ✅ 已解决（有一处前端残留） | 已接入 API 边界：`main.py:117,131,140,169,203,298` 与 `service.py:218,436` 的同步错误落库 | `test_provider_error_is_redacted_at_api_boundary`；残留见 N6 |
| P2-8 | README 目录树与实际不符 | 🟡 **部分解决** | README 已补 `routing.py/settings.py/security.py/mock_model.py/deepseek_model.py`、前端 `pages/`、`scripts/ui-smoke.mjs`、`docs/`；仍缺 `app/demo.py`、`app/mock_data.py`、`app/schemas.py`，REST 表未记录 `POST /api/runs` 的 `reprocess` 参数与新分页默认值 | — |
| P2-9 | 根目录 `package-lock.json`、临时目录、丢失的 UI 测试 | ✅ 已解决 | 根 `package-lock.json` 已删除；`.gitignore` 增加 `.review_tmp/`；检查提示词已归档为 `docs/first_version_review_prompt.md`；新增 `frontend/scripts/ui-smoke.mjs`（`package.json:test:ui`） | `npm run test:ui` 通过 |
| P2-10 | 前端单文件 616 行、重复 action 包装 | ✅ 已解决（有样式残留） | `App.tsx` 616→320 行，拆出 `pages/` 7 个页面与 `components/`；`changeMemory/changeCalendar` 合并为 `runAction`（`App.tsx:236-252`） | `typecheck`/`build` 通过；残留见 N3 |
| P2-11 | candidate 记忆无确认即参与召回 | ✅ 已解决 | `search_memories` 只要 `active`；候选需用户点"确认并启用"，确认时置信度提升到 ≥0.8（`repository.py:1082-1085`）；界面注明"待观察不会参与草稿或风险判断"（`MemoryPanel.tsx:58,66,68`） | `test_candidate_memory_does_not_participate_until_confirmed` |
| P2-12 | 日历冲突不覆盖待审批项 | ✅ 已解决 | `pages/CalendarPanel.tsx:122-146` 待审批标记 + `calendar-day-pending-conflict`；当天详情列出冲突对象（`:154`）；后端批准前二次校验返回 409（`service.py:521-529`） | `test_overlapping_calendar_event_is_blocked_but_adjacent_event_is_allowed`、`test:ui` 覆盖"日历待审批冲突" |

---

## 3. 阶段验收条件核对

| 阶段 | 验收条件（摘自 review §4.1） | 核对结果 |
|---|---|---|
| A 稳定性与安全边界 | 连续点击/刷新/重复提交不产生重复审批；已完成流程不被覆盖；批准前可对照原邮件；后端测试全部通过 | ✅ 前三条达标（P1-1/P1-2/P1-3 有专项测试与并发测试）；"后端测试全部通过"❌ 见 N1 |
| B 记忆可信度与规则闭环 | 无关联系人偏好不进草稿；高风险邮件有证据；候选记忆不悄悄生效；规则是否生效可由测试证明 | ✅ 全部达标；阈值 1.25 由合成样本测得（不是照抄示例值 0.8），证据分组在 `nodes.py:251-268` 与 `ApprovalList.tsx:30-31` 双端呈现 |
| C 前端结构与工程卫生 | 前端外观与行为无非预期变化；生产构建成功；Python 与前端测试全部通过；仓库只留有意提交的文件 | 🟡 拆分/构建/仓库卫生达标；"Python 测试全部通过"❌ 见 N1；`git status` 干净 |
| D 用户体验与可解释性 | 大量邮件不一次渲染；非技术用户看懂审批原因与轨迹；连接测试有反馈；日历冲突无需翻找审批列表 | ✅ 四条功能全部达标；但 review §4.2 协作流程第 4 条要求"对涉及界面的阶段进行一次人工走查并记录截图"，阶段 D 日志自述**未执行**（无浏览器实例）→ 见 N2 |

---

## 4. 本轮新发现的问题

| 编号 | 问题 | 证据 | 影响 | 优先级 | 建议 |
|---|---|---|---|---|---|
| N1 | **后端测试红灯**：`test_connection_check_does_not_change_last_sync_time` 断言过时。它在 `mail_sync_states` 中要求整行不存在，但 `save_mail_account` 自阶段 2（`3b98e68`）起就在绑定时插入 `status='idle'` 的同步行（`repository.py:251-258`）。用 `git worktree` 回到阶段 D 提交 `fe4bd68` 复现，同样失败 → 阶段 C/D 日志里"87 项全部通过"无法复现 | `tests/test_stage2_qq.py:192-205`；`app/persistence/repository.py:251-258`；本轮实跑 86 passed / 1 failed | 任何人 `git clone` 后第一条命令就是红的，直接削弱"有 87 项测试"的可信度 | **P0** | 把断言改为"连接测试不写 `last_synced_at`、状态仍为 `idle`"：`state = service.repository.get_sync_state(account["account_id"]); assert state["last_synced_at"] is None and state["status"] == "idle"`。修完重跑全量并在开发日志写明真实数字 |
| N2 | 阶段 D 的界面验收没有真正执行：UI 自动化只有 Vite SSR 静态渲染冒烟（`frontend/scripts/ui-smoke.mjs`），没有任何点击/交互/端到端验证；"加载更多""测试连接""月历切月与冲突点击""审批组内编辑草稿"这些本轮新增交互都没有自动化或人工记录 | 阶段 D 日志"当前会话没有可用浏览器实例，因此未执行自动点击和截图验收"；`tests/` 无 UI 测试（原 `test_ui.py` 未恢复） | 阶段 D 恰好改动最大（分页、中文标签、连接反馈、日历待审批冲突），一旦回归只能靠手点发现 | P1 | 补一个最小端到端：Playwright（或用本机 Chrome + CDP）跑"打开收件箱→搜索→加载更多→启动处理→审批→轨迹节点数"6 步；本轮会话同样无浏览器实例，属于环境限制，但应在日志中记为待办而不是"通过" |
| N3 | 前端拆分后仍存在超长单行 JSX：`AccountPanel.tsx:18,22,26`、`CalendarPanel.tsx:153,154,195,196,197` 单行 600–2000+ 字符 | 直接 `read_file` 可见行宽 | P2-10 的"易于定位修改"目标只完成了一半，改日历/账户页仍要在大段行内定位 | P2 | 拆出 `CalendarEventCard`、`CalendarApprovalCard`、`CalendarCreateForm`、`AccountDetails` 等小组件，先做等价重构、不加功能 |
| N4 | README 仍未完全同步：结构树缺 `app/demo.py`、`app/mock_data.py`、`app/schemas.py`；REST 表未写 `POST /api/runs` 的 `reprocess`、`GET /api/messages` 的默认 `limit` | `README.md:84-131,246-270` vs `app/` 实际文件、`app/api_schemas.py:10-19`、`app/main.py:142-151` | 新读者定位不到 `demo.py`（阶段 0 演示入口），也不知道重复处理需要显式 `reprocess` | P2 | 用一轮纯文档提交补齐，避免和代码改动混在一起 |
| N5 | `/api/calendar/free-slots` 仍然没有前端入口，产品闭环缺失一半：能查空闲却不能用来排期；另外 15/480 分钟边界没有测试 | 全仓 grep `free-slots` 仅出现在 `app/main.py:248`、`app/service.py:448`、`tests/test_stage4_calendar.py`；前端零引用 | review §7.3 已把它列为"看起来高级但价值偏弱"的证据，至今未变 | P2 | 在"新建日程申请"表单旁加"找空闲时段"按钮（调 `/api/calendar/free-slots`，点击候选时间回填表单），并补 15/480 边界与相邻日程测试 |
| N6 | P2-7 类残留死代码：前端仍在剥离后端已不产生的旧备注 | `pages/ApprovalList.tsx:12` 的正则"（已应用偏好：…）"，后端 grep 无生产者 | 阅读成本，且容易让人误以为后端还会加备注 | P3 | 删除该正则，或在注释/文档中说明保留原因（仅兼容历史任务）；若保留，应与 N7 一起处理 |
| N7 | 审批"是否改过草稿"的判断不一致：`App.tsx:135-139` 拿 UI 显示文本与**未剥离**的原始 `payload.body` 比较，历史任务上可能把剥离后的文本当作 `edited_draft` 发出去 | `App.tsx:135-139` 与 `ApprovalList.tsx:12` 两处对同一字段做了不同处理 | 低概率（仅影响阶段 2 之前产生的旧审批任务），但会污染"用户改稿"这一学习信号 | P3 | 把剥离逻辑下沉到一处（例如后端读取时清洗，或前端统一用 `displayOriginal` 作比较基准） |
| N8 | 记忆相关性阈值 1.25 是硬编码常量，取值来源只写在 docstring 里，没有配置项，也没有在真实数据（本机 267 封邮件）上复测；中文主题匹配依赖双字词重叠，只有 1 个合成用例覆盖 | `repository.py:950-955,1016,1025`；阈值相关测试仅 `test_retrieval_excludes_irrelevant_contact_and_candidate` | 阈值不合适时只能改代码；真实邮箱下可能出现"该召回的没召回"而无人察觉 | P2 | 抽成 `Settings` 项（如 `MEMFLOW_MEMORY_MIN_SCORE`），并加一个用真实/脱敏样本的评测脚本记录 recall 与误召比例 |
| N9 | 本机 API 无鉴权，并发保护只在单进程内（`threading.Lock`）；任何本机进程都能直接调用审批/发送接口，`uvicorn --workers>1` 时去重不再成立 | `app/service.py:75,367`；`app/main.py` 全部路由无依赖注入式鉴权；仅靠 CORS 限制浏览器跨源 | 属单机 MVP 的已知边界，但 README 未写明，容易被误认为具备生产级隔离 | P3 | 在 README"阶段边界"里明确写清两条限制（无鉴权、单进程假设），不引入额外框架 |
| N10 | 措辞问题：`apply_memory_rules` 的中文说明写作"消费受支持的程序规则"（consume 直译） | `app/nodes.py:77-78` | 少量阅读障碍 | P3 | 改为"应用/执行受支持的程序规则" |

---

## 5. 仍然没做的原始条目（不是本轮的错，但要记账）

### 5.1 review §12 的"能力（差异化）"三项全部未实现

| 项 | 状态 | 说明 |
|---|---|---|
| `triage_email` 输出结构化 `plan` + 工具注册表 | ❌ 未做 | 全仓无 `plan` 字段、无 `TOOLS` 注册表；路由仍是固定映射表（`app/routing.py`），Agent 自主性评分维持 5/10 |
| `priority` 字段与"记忆提升优先级" | ❌ 未做 | 全仓 grep 无 `priority`；分类与风险之外没有优先级概念 |
| 任务与截止时间抽取（含"未完成承诺"记忆） | ❌ 未做 | 全仓无 `deadline`/`due`；只有日程时间正则（`nodes.py:136-156`），业务闭环仍有缺口 |

### 5.2 review §11 的 10 条测试建议

| 序号 | 建议 | 状态 |
|---:|---|---|
| 1 | `test_start_run_is_idempotent` | ✅ `test_duplicate_start_is_idempotent_per_thread_and_email` |
| 2 | `test_memory_influences_priority` | ❌ 无 `priority` 概念，前置功能未做 |
| 3 | `test_retrieval_excludes_irrelevant_memory` | ✅ `test_retrieval_excludes_irrelevant_contact_and_candidate` |
| 4 | `test_escalate_path_retrieves_memory` | ✅ `test_escalate_path_retrieves_memory_evidence` |
| 5 | `test_node_value_error_returns_422` | ✅ 同名 |
| 6 | `test_mock_draft_uses_preference`（或显式断言不影响） | ❌ 未做：`MockModel.draft` 仍完全忽略记忆（`app/mock_model.py:170-180`），默认演示形态下记忆对草稿零影响 |
| 7 | 前端冒烟/交互测试 | 🟡 SSR 静态渲染有（`scripts/ui-smoke.mjs`），交互与端到端没有（见 N2） |
| 8 | `test_inbox_pagination` | ✅ `test_messages_support_search_and_pagination` |
| 9 | 日历边界：月历跨天分组、free-slots 15/480 边界 | 🟡 重叠/相邻有覆盖，时长边界与月历分组分组逻辑（纯前端）未测 |
| 10 | `test_session_memory_not_recalled` | ✅ `test_session_memory_is_audit_only_and_never_recalled` |

### 5.3 review §5 的体验建议

1 审批页原文 ✅、2 收件箱分页+省略 ⚠️（已分页，但卡片正文仍是固定高度内滚动，未改 3 行省略）、3 技术标识（卡片仍展示 `message_id` 徽标，如 `qq:1613480492:605`）🟡、4 轨迹讲人话 ✅、5 处理中节点级反馈 ❌（启动按钮仍只有单一文案，无节点级进度）。

---

## 6. 与开发路线（`20260920_MemFlow_Mail实施落地与开发路线_v1.0.md`）的差距

| 路线图条目 | 现状 |
|---|---|
| 阶段 0–4 主体（图、HITL、QQ 接入、四层记忆、日历 Provider 抽象 + 产品前端） | ✅ 已落地 |
| §8.1 日历接口用飞书日历（国内优先） | 🟡 仍是 `MockCalendarProvider`，接口已抽象，换 Provider 不影响 HITL 边界 |
| §8.3 页面第 1、3 项（注册登录、多邮箱统一收件箱） | ❌ 按阶段边界刻意不做 |
| §8.3 页面第 10 项（评测面板） | ❌ 未做 |
| §12.3 评测数据集（≥100 封合成/脱敏邮件） | ❌ 未做 |
| §12.4 核心指标（分类 F1、高风险召回、Recall@K、人工修改率、审批拒绝率、p50/p95、Token 成本） | ❌ 未做（`agent_runs` 已有足够字段可算其中多数，缺的是脚本与面板） |
| §15.1 代码交付中的 Docker Compose、评测脚本 | ❌ 未做（评测脚本同 §12.3） |
| §15.2 文档交付：系统架构说明、分层记忆设计、HITL 状态转换说明、邮箱 Provider 接入说明、安全设计、评测数据集说明、评测结果报告、演示步骤与截图 | ❌ `docs/` 目前只有两份检查文档；上面除"演示步骤"外全部缺失 |
| §15.3 演示场景第 8、10 项（下一封相似邮件草稿更符合偏好、评测面板） | 🟡 第 8 项在 DeepSeek 模式下成立（偏好进提示词），Mock 模式不成立；第 10 项缺失 |

> 注：路线图的 §15 属"最终交付清单"，现阶段不齐全不算缺陷，但 §15.2 的架构/记忆/HITL/安全四份说明成本低、对简历与面试价值高，建议优先补。

---

## 7. 复核验证记录（可复现）

| 命令 | 结果 |
|---|---|
| `uv run pytest -q --basetemp=data/pytest-review -p no:cacheprovider` | **86 passed / 1 failed**（共 87 项，唯一失败见 N1） |
| 单测复现：`uv run pytest tests/test_stage2_qq.py::test_connection_check_does_not_change_last_sync_time` | `1 failed in 0.59s`（`AssertionError: assert {...} is None`） |
| `git worktree add <tmp> fe4bd68 --detach` + 同一单测（阶段 D 提交） | 同样 `FAILED` → 该红灯自阶段 D 起就存在，非本轮引入 |
| `cd frontend && npm run typecheck` | 通过（`tsc --noEmit` 无输出） |
| `cd frontend && npm run test:ui` | 通过：`UI smoke: pagination, Chinese labels, connection feedback, calendar conflicts, and trace explanation rendered successfully.` |
| `cd frontend && npm run build` | 通过：27 modules，`dist/assets/index-Ci6oRyGo.js` 263.97 kB（gzip 81.93 kB） |
| 全仓 grep：`priority` / `deadline` / `free-slots`(前端) / `rule_code` 生产者与消费者 | 与第 4、5 节结论一致 |
| `git status --short` | 干净（复核期间未改动业务代码） |

测试总数口径：`tests/` 共 83 个 `def test_`，其中 `tests/test_routing.py` 两处 `parametrize` 展开为 4 + 2，合计 **87 项**。

> 环境备注（非项目问题）：本机会话沙箱中 pytest 直接输出经管道时经常丢失最后的统计行，因此上面的 86/1 由"87 项总数 − 1 项 FAILED"与单测运行结果交叉确认；`pytest` 默认临时目录在本机被拒绝访问，需 `--basetemp=<项目内目录>`。

---

## 8. 建议的下一步（按批次，每批单独提交）

| 批次 | 内容 | 完成标志 |
|---|---|---|
| 第 1 批（半天） | N1 修断言并复跑全量；把真实测试数字回写 `DEVELOPMENT_LOG.md` | `uv run pytest` 全绿，日志中的数字与实际一致 |
| 第 2 批（1 天） | N4 + N6 + N7 + N10：README 补齐、清理旧备注剥离、统一"是否改稿"判断、修措辞 | 纯文档/等价重构提交；测试与构建仍全绿 |
| 第 3 批（1–2 天） | N3：拆分 `CalendarPanel`/`AccountPanel` 超长行；N5：接上 `/api/calendar/free-slots` 前端入口 + 边界测试 | 单行 JSX 显著下降；用户可在界面上找空闲时段排期 |
| 第 4 批（2 天） | N2：用本机 Chrome + CDP 或 Playwright 补 6 步端到端，并留下截图作为阶段 D 的补验收 | 有一条可重跑的端到端脚本 + 界面截图 |
| 第 5 批（能力，需单独会话） | `plan` + 工具注册表、`priority`、任务/截止时间抽取（review §12 能力三项） | 轨迹页能看到"计划与工具选择理由"，同联系人第二次来信优先级可解释地提升 |
| 第 6 批（差异化文档） | §15.2 的架构说明、分层记忆设计、HITL 状态转换、安全设计四份文档 | `docs/` 具备可交付的说明文档 |

---

## 附：本轮未做的验证

- **没有**启动前后端做浏览器点击走查与截图（本会话无可用浏览器实例），因此界面类结论均来自源代码与 SSR 冒烟输出，不是真机走查。
- **没有**使用真实 QQ 授权码做收发验收，也**没有**调用真实 DeepSeek 接口；相关结论依赖离线测试与代码阅读。
- **没有**修改任何业务代码、`.env` 或数据文件；复核只新增本报告。

---

## 9. 2026-09-30 后续实施更新

原第 5 批“能力”三项已经全部实现：

| 能力 | 当前状态 | 可体验结果 |
|---|---|---|
| 默认草稿应用记忆 | ✅ 完成 | 启用或停用联系人偏好后重新处理同一邮件，草稿语气和轨迹中的应用记忆数会变化 |
| 任务与截止时间抽取 | ✅ 完成 | 审批页显示明确待办与原始截止表达，轨迹显示提取数量 |
| 可解释优先级 | ✅ 完成 | 邮件显示低、普通、高、紧急优先级及具体依据；相关记忆只能向上提升 |
| `plan` + 工具注册表 | ✅ 完成 | 普通回复为 6 步、高风险为 4 步、通知为 1 步；发信步骤始终要求人工批准 |

最新验证为后端 129 项测试全部通过，前端类型检查、UI 冒烟和生产构建全部通过。历史章节保留当时的检查结论与测试数字，以上表格代表当前实现状态。
