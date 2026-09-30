# MemFlow Mail 二次检查报告（codex 修复后的独立复核）

> 检查时间：2026-09-24
> 检查对象：`main` 分支 HEAD `61c932e`（含 `5613d50` → `61c932e` 五个修复提交），工作区另有未提交的 `DEVELOPMENT_LOG.md` 改动与未跟踪的 `docs/optimization_progress_review.md`
> 对比基线：`b99d6a6`（第一版检查提交）与 `docs/first_version_review.md`（第一轮报告）
> 检查方式：读代码 + 实跑测试 + 真机浏览器走查（系统 Chrome + CDP）+ 真实库副本评测 + 与 `b99d6a6` 代码对照复现
> 报告位置：`docs/second_version_review.md`

---

## 1. 结论速览

| 维度 | 结果 |
|---|---|
| 第一轮 18 个问题 | **15 项已真正解决，3 项部分解决**（P1-5 记忆相关性、P2-7 前端残留、P2-8 README） |
| 后端测试（我独立复跑） | **87 项：86 通过 / 1 失败**（`test_connection_check_does_not_change_last_sync_time`），与 codex 复核数字一致 |
| 该红灯的成因（我独立定位） | 该测试**由 `fe4bd68` 引入且从未通过**；`b99d6a6` 第一版 65 项是全绿。所以"第一版测试全绿"成立，红灯是阶段 D 自己引入的，且**是测试断言写错**（与产品行为不符），不是产品坏了 |
| 前端 | `typecheck`、`test:ui`、`build` 全部通过；浏览器实测无控制台错误（仅 favicon 404） |
| codex 复核报告的 N1–N10 | 8 项确认；1 项结论需要修正（N1 的表述）；**N2（界面走查缺失）本轮已由我用真机浏览器补做并留证** |
| **本轮新发现问题** | **8 项：2 项 P1、5 项 P2、1 项 P3**，其中 `N-A1`（群发头让高风险邮件不再进入人工审核）是安全相关的功能回归 |
| 完成度评分 | 第一版 72/100 → **当前 78/100** |

**一句话结论**：codex 把第一轮点的问题基本都真的修掉了，而且修得比我预期扎实（幂等、异常映射、证据分组、原文展示、分页、轨迹可解释性都能用真实浏览器复现）；但修复过程引入了两个新问题——一个安全优先级回归（`N-A1`），一个"相关性"承诺没有兑现（`N-A2`）——并且 `DEVELOPMENT_LOG` 里有两条"全部通过"的验证记录与当前实际不符。

---

## 2. 本轮验证方法（可复现）

| 手段 | 具体做法 |
|---|---|
| 测试 | `uv run pytest -q -p no:cacheprovider --basetemp=data/review-20260922/pt-r2` → 86 passed / 1 failed |
| 前端 | `npm run typecheck`、`npm run test:ui`、`npm run build`（27 modules，产物与仓库内 `dist` 一致） |
| 实例 A（Mock） | `MEMFLOW_MODEL_PROVIDER=mock MEMFLOW_DB_PATH=data/review-20260922/r2-mock.sqlite3 uvicorn --port 8010`：完整流程、幂等、错误映射、记忆确认流程（HTTP 层，见 `.review_tmp/api_flow_r2.py`） |
| 实例 B（真实数据副本） | 复制 `data/memflow_mail.sqlite3`（含 -wal/-shm）到 `data/review-20260922/realdata.sqlite3`，以 mock 模型在 8020 启动：272 封真实邮件、真实记忆、真实日程，用于分页/搜索/轨迹/记忆/日历走查（**不触碰真实邮箱、不调用 DeepSeek**） |
| 真机浏览器 | 系统 Chrome 153 + 原生 CDP（`--headless=new --remote-debugging-port=9222`），脚本与 11 张截图见 `.review_tmp/ui_r2.py`、`.review_tmp/calendar_r2.py`、`.review_tmp/shots-r2/` |
| 记忆评测 | 用真实库副本对全部 272 封邮件逐封调用 `search_memories`，统计召回构成（`.review_tmp/realdata_r2.py`） |
| 回归对照 | 用 `git show b99d6a6:app/mock_model.py` 载入旧分类器，对同一封邮件对比新旧判定（`.review_tmp/bulk_risk_r2.py`） |
| 未做 | 未绑定/同步真实邮箱、未调用真实 DeepSeek、未压测、未改动任何业务代码与环境变量 |

---

## 3. 第一轮 18 个问题逐条复核（我的独立结论）

| 编号 | 结论 | 我的验证证据 |
|---|---|---|
| P1-1 同 thread 重复启动污染状态 | ✅ 已解决 | 同 `thread_id` 二次提交返回既有运行、轨迹仍是 6~9 条无重复、审批任务仍为 1 条；同 `thread_id` 换邮件返回 409；`app/service.py:367-395` |
| P1-2 同一封邮件可无限重复处理 | ✅ 已解决（有一处静默细节见 N-A5） | 同邮件换新 `thread_id` 返回既有运行（mock-001 运行数保持 1）；待审批期间重复提交不新增任务；只有 `reprocess=True` 且无待审批任务时才新建 |
| P1-3 审批页看不到原文 | ✅ 已解决 | 浏览器实测：审批卡片顶部出现“原始邮件 / FROM 王老师 / 项目进度确认 / 正文”，来源 `app/nodes.py:245-250`、`frontend/src/pages/ApprovalList.tsx:21-26`；旧任务由 `service.py:335-348` 回填 |
| P1-4 收件箱一次渲染全部邮件 | ✅ 已解决 | 真实 272 封：首屏“已显示 12 / 272 封”+“加载更多（剩余 260 封）”，点击后 24/272；文档高度从第一版的 34079px 降到 2125px；搜索“房租”得 1/1，清除后恢复；`app/main.py:142-151`、`repository.py:386-430` |
| P1-5 记忆检索无阈值、证据夸大 | 🟡 **部分解决** | 好的一面：candidate 记忆确实不再参与（实测未确认前召回为 0）、带联系人的无关记忆被挡住（小李的邮件不再召回房东偏好）、证据被分成“与本次邮件强相关的记忆 / 系统背景规则”。**但**：没有 `contact` 字段的 semantic 记忆仍然无条件附加到每一封邮件 → 见 N-A2（真实数据实测 272/272 封都有“强相关”记忆，含 score 0.653 的误召） |
| P1-6 ESCALATE 不检索记忆 | ✅ 已解决 | mock-004（付款账号变更）现在走 `retrieve_memory → apply_memory_rules → review_action`，`used_memories` 非空，`reason_codes = [HIGH_RISK_CONTENT, SENSITIVE_ACTION_REQUIRES_REVIEW]`；`app/routing.py:9-14`、`graph.py:52-68` |
| P2-1 枚举英文直出 | ✅ 已解决 | 浏览器实测：`高风险`、`邮件包含高风险内容`、`敏感操作必须人工确认`、节点名 `解析邮件/判断处理方式/查找相关记忆/应用安全规则/…`；`frontend/src/labels.ts` |
| P2-2 轨迹页信息量过低 | ✅ 已解决 | 概览含邮件主题/发件人/运行时间/路由原因/最终执行；节点带说明（“找到 9 条相关记忆”“使用 deepseek 生成草稿”“人工决定：批准”）；运行下拉为“主题 · 时间”而非裸 thread_id |
| P2-3 前端无连接测试入口 | ✅ 已解决（未对真实邮箱点击） | `AccountPanel` 渲染“测试连接”，`App.tsx:222-235` 有 testing/success/error 三态反馈；HTTP 层验证未绑定时返回 409。为避免真实 IMAP 登录，我**没有**在绑定真实账号的实例上点击该按钮（这是本轮唯一的刻意未做项） |
| P2-4 节点异常直接 500 | ✅ 已解决 | 我往真实库副本插入一封缺 `subject/body` 的 `qq:` 邮件并调用 `POST /api/runs` → **422** `{"detail":"Mock email is missing required fields: subject, body"}`（第一版会是 500）；`app/main.py:156-169` |
| P2-5 会话记忆永不召回、命名不符 | ✅ 已解决 | 检索 SQL 只取 semantic/episodic/procedural；界面改叫“运行审计”，列表页写明“永不参与召回”（浏览器实测文案存在），并有专项测试 |
| P2-6 `rule_code` 无人消费 | ✅ 已解决（价值面偏窄） | 新增 `apply_memory_rules` 节点：只允许把分类提升为 `ESCALATE/high`。实测“收款确认单”（不含高风险词表词）被规则提升为 ESCALATE，原因码出现 `SENSITIVE_ACTION_REQUIRES_REVIEW`。但见 N-A6 附近的说明：规则关键词与分类器词表高度重复，真正只有“收款”一词带来额外覆盖 |
| P2-7 `redact_sensitive` 死代码 | 🟡 部分解决 | 已接入 API 边界（`main.py` 多处）与同步错误落库；**前端仍在剥离后端已不产生的旧备注**（`ApprovalList.tsx:12` 的正则、`App.tsx:135-139` 用未剥离文本比较），codex 的 N6/N7 仍然成立 |
| P2-8 README 目录树 | 🟡 部分解决 | 已补 `routing.py/settings.py/security.py/mock_model.py/deepseek_model.py`、`pages/`、`scripts/ui-smoke.mjs`；仍缺 `app/demo.py`、`app/mock_data.py`、`app/schemas.py`，未记录 `POST /api/runs` 的 `reprocess`；另外 README 三处仍宣称“SQLite FTS5 全文检索”而检索已不再使用 FTS（N-A4） |
| P2-9 仓库卫生 | ✅ 已解决 | 根 `package-lock.json` 已删；`.gitignore` 增加 `.review_tmp/`；检查提示词归档为 `docs/first_version_review_prompt.md`；新增 `frontend/scripts/ui-smoke.mjs`（性质见 N2 的说明：SSR 静态渲染，不是交互测试） |
| P2-10 前端单文件/重复包装 | ✅ 已解决（样式层残留） | `App.tsx` 616→320 行，拆出 `pages/` 7 个页面 + `components/`，`changeMemory/changeCalendar` 合并为 `runAction`；残留超长单行见 N3 |
| P2-11 candidate 无确认即参与召回 | ✅ 已解决 | 检索只要 `active`；界面有“确认并启用”，确认时置信度 0.4→0.8（实测），文案写明“待观察不会参与草稿或风险判断” |
| P2-12 日历冲突不覆盖待审批项 | ✅ 已解决 | 后端批准前二次校验：对冲突申请直接批准返回 409「日程时间冲突，请先调整时间：项目组会」；界面出现“待审批日程与现有安排时间重叠”提示与月历待审批标记（浏览器实测 `.calendar-day-pending-conflict` 命中 1） |

---

## 4. 对 codex 复核报告（`docs/optimization_progress_review.md`）的复核

| 编号 | codex 结论 | 我的复核 |
|---|---|---|
| N1 | 后端测试红灯，断言过时，且“自阶段 D 起就存在” | ✅ 红灯与成因确认；我用 `git show` 逐提交验证：该测试在 `b99d6a6`/`5613d50`/`965abaa`/`dcf3ad5`/`949c4bf` **都不存在**，首次出现于 `fe4bd68`，即 codex 自己的阶段 D 提交，从未通过。建议的修断言方向正确（改断言，不改产品行为）。**需修正的表述**：红灯只在 `fe4bd68` 之后存在，第一版 `b99d6a6` 是 65/65 全绿 |
| N2 | 阶段 D 界面验收没有真正执行 | ✅ 确认（测试是 SSR 静态渲染，无点击/交互）。**本轮我补齐了这项**：真机 Chrome + CDP 走查了分页、加载更多、搜索、清除、详情、启动处理、审批（含原文与证据分组）、批准发送、轨迹、记忆页、日历待审批冲突，截图在 `.review_tmp/shots-r2/`，全部通过且无控制台错误 |
| N3 | 拆分后仍有 600–2000+ 字符单行 JSX | ✅ 确认并量化：`CalendarPanel.tsx` 最长 2123 字符、`MemoryPanel.tsx` 979、`AccountPanel.tsx` 844、`ApprovalList.tsx` 559 |
| N4 | README 仍未完全同步 | ✅ 确认，并补充：还漏了 `reprocess` 参数与 FTS5 描述（N-A4） |
| N5 | `/api/calendar/free-slots` 无前端入口 | ✅ 确认（前端仍零引用）；边界我补测：`duration_minutes=10` → 422、`480` → 200、开始晚于结束 → 422 |
| N6 | 前端残留旧备注剥离正则 | ✅ 确认（`ApprovalList.tsx:12`），并确认后端无生产者 |
| N7 | 是否改稿的判断不一致 | ✅ 确认（`App.tsx:135-139` 用未剥离的 `payload.body` 比较），仅影响历史任务 |
| N8 | 阈值 1.25 硬编码、未在真实数据上复测 | ✅ 确认，且**我用真实库副本做了评测**，结论比 N8 更严重 → 见 N-A2、N-A3 |
| N9 | 无鉴权、去重锁只覆盖单进程 | ✅ 确认（`threading.Lock`；README 未写明），属单机 MVP 的已知边界 |
| N10 | “消费受支持的程序规则”措辞 | ✅ 确认（`app/nodes.py:77-78`），本轮未改 |

---

## 5. 本轮新发现的问题

| 编号 | 问题 | 证据位置 | 影响 | 优先级 | 建议 |
|---|---|---|---|---|---|
| N-A1 | **群发/免回复标记让高风险邮件不再进入人工审核**：分类顺序改为「验证码 → 群发/免回复 → 高风险 → 自动推送」，而 `b99d6a6` 是「高风险 → 自动推送」。实测同一封“请把合同款转账到新账号”的邮件：带 `Precedence: bulk` → `NOTIFY/low`、轨迹只有 `parse_email→triage_email→update_memory`、无草稿、无记忆、**无待审批任务**；把群发头去掉 → `ESCALATE/high` + 待审批。`b99d6a6` 的分类器对带群发头的同一封邮件判定为 `ESCALATE/high`。另外正文写“请勿回复”和 `List-Unsubscribe` 都能触发同样的降级 | `app/mock_model.py:43-79`（群发判定在 81-101 的高风险判定之前）；对照 `git show b99d6a6:app/mock_model.py`；`.review_tmp/bulk_risk_r2.py` | 攻击者可控的邮件头（`Precedence`/`List-Unsubscribe`/正文“请勿回复”）可以把“付款、账号变更、合同”这类最关键邮件静默降级成“仅通知”，而 NOTIFY 路径不检索记忆也不应用规则，等于绕过了整套安全设计；与 README“安全分类始终保留确定性规则”的承诺相冲突 | **P1** | 把高风险内容判定提到群发/免回复判定**之前**（或至少在“群发 + 高风险词”同时命中时强制 `ESCALATE` 并保留 `SENSITIVE_ACTION_REQUIRES_REVIEW` 原因码）；补三条测试：`bulk + 付款`、`list_unsubscribe + 账号`、正文“请勿回复”+`转账`，断言必须为 `ESCALATE`。真实库现状：272 封里有 9 封含风险词，其中 **0 封**是因这条路径被降级（唯一降级的 Steam 帐户改动邮件没有群发头），所以目前是**潜在风险而非已发生的数据损失** |
| N-A2 | **“相关性”承诺没有兑现**：没有 `contact` 字段的 semantic 记忆会被**无条件**附加到每一封邮件，仍显示在“与本次邮件强相关的记忆”里 | `app/persistence/repository.py:1015-1030`（`elif item["memory_type"] == "semantic"` 分支不做分数与主题校验）；真实数据实测：**272/272 封邮件都有“强相关”记忆**；Steam、腾讯音乐、ssrbox、Instagram 的邮件都被附上两条 Instagram 专用偏好（“太正式了，生活化的场景无须正式回答”“可以发送，比较符合生活化口语”），匹配分仅 **0.653**，低于代码宣称的 1.25 阈值 | 审批页会把无关记忆算作“强相关依据”，第一轮 P1-5 的核心问题只解决了“带联系人”那一半；DeepSeek 草稿同样收到这些无关偏好 | **P1** | 无 `contact` 的 semantic 记忆也要过门槛（要求 `topic_match` 或 `score ≥ 阈值`），或把它们单独归入“通用偏好”分组并在界面上与“强相关”区分；同时把 `MEMFLOW_MEMORY_MIN_SCORE` 抽成配置 |
| N-A3 | 阈值 1.25 只对带联系人的记忆生效，且为硬编码常量、取值依据只写在 docstring 里 | `repository.py:941-955,1016,1025` | 参数不可调；真实数据下“该召回的没召回/不该召回的召回了”都无人察觉 | P2 | 抽成 `Settings` 项；加一个用真实/脱敏样本的评测脚本输出召回与误召比例（本轮脚本 `.review_tmp/realdata_r2.py` 可直接演进成它） |
| N-A4 | FTS5 索引仍在写入但**已不再被查询**，README 三处仍把 FTS5 全文检索列为能力 | `repository.py` 已无 `memories_fts MATCH`（仍有两处 `INSERT INTO memories_fts`）；`README.md:14,39,295` | 技术栈描述与实现不符；索引付出写入成本却无收益 | P2 | 要么把 FTS 重新用于候选召回（与大词重叠法组合），要么删掉索引与 README 里的三处描述 |
| N-A5 | `reprocess=True` 在存在待审批任务时被静默忽略；复用既有运行时仍返回 201 | 实测：待审批期间 `POST /api/runs {reprocess:true}` 返回既有运行且不新增；`app/service.py:381-395`（pending 判定在 reprocess 之前）；`app/main.py:153` 恒为 201 | 调用方无法区分“新建”与“复用”，"明确重新处理"在有待审批任务时点了没反应也不提示 | P2 | 复用既有运行时返回 200 并带 `reused: true`；如果传了 `reprocess` 但被 pending 挡住，返回一条可读提示 |
| N-A6 | 高风险关键词表在真实邮箱上精度很差，人工审批被营销邮件占满 | 真实库 9 封含风险词的邮件中 8 封判为 `ESCALATE/high`，逐条看都是营销/推广/安全宣传：`《THE FINALS》…`（命中“关注我们的社交**账号**”）、`【Biuuu】感谢购买A套餐`（命中英文页脚 “billing e.g. **invoice**s”）、`QQ邮箱安全提醒：警惕7类高发诈骗邮件`（命中“账号/转账”）、腾讯音乐绿钻开通、GLM 团队版推广、Embark ×2 | 用户拿到的是“高风险人工处理”的垃圾任务，久了就会条件反射式点“不发送，仅标记已处理”，人机协同的价值被稀释 | P2 | 命中策略加边界条件：要求敏感词出现在请求语境的句子（“请/需要/尽快 + 付款/转账/账号变更”），或要求同一段落出现动作动词；把“关注账号/社交账号”这类搭配列入排除表；对纯营销发件人（`noreply@` + 营销页脚）优先级降到 NOTIFY |
| N-A7 | 验证记录与实际不符 + 文档树遗漏 | `DEVELOPMENT_LOG.md` 中 `fe4bd68` 与 `61c932e` 两条都写“87 项后端测试全部通过”，而当前（且自 `fe4bd68` 起）为 86/1；README 的 `docs/` 树未含 `docs/optimization_progress_review.md`；`DEVELOPMENT_LOG.md` 的复核条目未提交、复核报告未跟踪 | 任何人 clone 后第一条命令就是红的，而日志写着全绿，直接削弱“有 87 项测试”的可信度 | P2（修复动作 = N1 + 一次文档提交） | 先修断言让测试变绿，再把真实数字回写日志；顺手把 `optimization_progress_review.md` 与日志一起提交 |
| N-A8 | “删除全部普通注释”这一提交把解释**为什么**的注释也删掉了 | `61c932e` 的 diff：`thinking: {"type":"disabled"}` 上方“关闭思考模式可避免推理耗尽输出额度”、空响应重试原因、`region` 说明等全部删除；唯一非注释删除是 `frontend/src/vite-env.d.ts` | 目前不影响功能（docstring 保留、`import.meta.env` 未被使用），但排障时失去了设计意图 | P3 | 主函数保留 docstring 之外的“为什么”注释（1–2 行即可），或把理由写进 docstring；`vite-env.d.ts` 删除后若将来要用 `import.meta.env` 需要恢复 |

---

## 6. 修复质量总评

**修得到位（有代码 + 测试 + 我用真机复现）**

1. `service.start()` 的幂等与冲突边界（P1-1/P1-2）：同时覆盖了“同线程复用”“同线程换邮件 409”“同邮件复用”“显式 reprocess”“并发启动只产生一个待审批”五种情况，是本轮质量最高的一处改动。
2. 异常语义分层（P2-4）：我用一封真正缺字段的邮件端到端验证到 422，而不是只看代码。
3. 记忆证据分组与候选确认（P2-11 + P1-5 的一半）：阈值、分组、确认提升置信度、轨迹与审批双端展示，形成了一条可验证的链路。
4. 前端拆分与可解释性（P2-1/P2-2/P2-10）：`App.tsx` 616→320 行，7 个页面组件，中文标签、轨迹概览、运行下拉可读化，真机走查无回归。

**需要返工**

1. `N-A1`（P1）：分类优先级顺序造成的安全回归，改动量很小（把高风险判定提前 + 3 条测试），但性质重要，应最先修。
2. `N-A2`（P1）：无联系人记忆的门槛缺失，让“强相关”这个词在真实邮箱里名不副实。
3. `N1`（P0，沿用 codex 结论）：测试红灯 + 日志声称全绿，必须先让 `uv run pytest` 全绿再谈其它。

---

## 7. Agent / 记忆 / 差异化重新评估

| 维度 | 第一版 | 现在 | 依据 |
|---|---|---|---|
| 产品价值 | 7 | **7.5** | 分页搜索、审批看原文、连接测试反馈、日历冲突提示都落地了；仍限单用户单邮箱、日历为 Mock |
| Agent 特征 | 5 | **5.5** | 新增 `apply_memory_rules`：检索结果可以改变路由（把 DRAFT 提升为 ESCALATE）并把依据写进原因码，这是“观察后调整”的第一个真实环节；但仍无计划产物、无工具选择，且该规则与分类器词表重复、实际只多覆盖“收款”一词 |
| 记忆能力 | 6 | **7** | 阈值 + 联系人门槛 + 候选需确认 + 背景规则分组 + 轨迹展示，都是真实变化；扣分在 N-A2/N-A3 |
| 可解释性 | 7 | **8.5** | 审批页有原文与证据分组，轨迹页有概览/节点说明/记忆列表/中文标签，运行可按主题与时间定位 —— 这是我两轮里提升最大的一项 |
| 人机协同 | 8 | **7.5** | 发送与日历写操作的审批边界仍然不可绕过（后端二次校验、冲突 409、幂等键都在）；扣分在 N-A1：邮件头可以把高风险邮件降级到“无需人工” |
| 工程完整度 | 7 | **8** | 87 项测试、前端拆分、UI 冒烟、分页 API、错误脱敏；扣分在红灯 + 日志数字不实 + 单行 JSX 残留 |
| 差异化 | 5 | **5.5** | “记忆证据分组 + 规则可提升风险 + 全链路审批”开始有辨识度；分类与草稿仍同质化 |
| 简历价值 | 7 | **7.5** | 幂等/并发/异常分层 + 记忆可信度 + 可解释轨迹，都是能讲清技术权衡的素材（尤其“为什么宁可让用户多点一次确认”） |
| **完成度** | 72 | **78 / 100** | — |

**面试时会被追问、需要先补好的点**：① 分类优先级为什么把邮件头放在内容之前（`N-A1`）；② “强相关记忆”的判定标准是什么（`N-A2`，现有答案“0.653 也算强相关”讲不通）；③ 87 项测试里那条红灯（`N1`）。

---

## 8. 下一步清单（按批次，每批一个可验证的提交）

| 批次 | 内容 | 完成标志 |
|---|---|---|
| 第 1 批（半天） | 修 `N1` 断言 → 全绿；把真实数字回写 `DEVELOPMENT_LOG.md`；提交未跟踪的复核报告 | `uv run pytest` 87/87 通过，日志数字与实际一致 |
| 第 2 批（半天） | `N-A1`：高风险判定提前到群发/免回复判定之前；补 3 条“群发头 + 高风险词必须 ESCALATE”的测试 | 同一封付款钓鱼邮件带/不带群发头都进入高风险人工审核 |
| 第 3 批（1 天） | `N-A2`/`N-A3`：无联系人记忆也要过门槛或单列“通用偏好”；阈值抽成配置；用真实/脱敏样本跑一次召回与误召统计 | 审批页不再出现 score < 阈值却被标为“强相关”的记忆 |
| 第 4 批（1 天） | `N-A4`（FTS 或删索引 + README 三处）、`N-A5`（复用返回 200 + `reused` 标记）、`N-A6`（敏感词加语境条件与排除表）、`P2-8`/`N-A7` 文档补齐 | README 与实现一致；营销邮件不再生成高风险审批任务 |
| 第 5 批（1–2 天） | 能力项（第一轮 §12 仍未做）：`plan` + 工具注册表、`priority` 字段、任务/截止时间抽取 | 轨迹页能看到“计划与工具选择理由”；同联系人第二封邮件优先级可解释地提升 |
| 第 6 批（1 天） | `N-A8` + `N3`：补回关键“为什么”注释；拆 `CalendarPanel`/`MemoryPanel` 的超长行；把本轮 CDP 走查脚本固化进仓库（`.review_tmp` 已在 gitignore，建议挪到 `frontend/scripts/` 或 `tools/`） | 单行 JSX 显著下降；UI 走查可重复执行 |

---

## 9. 附：本轮产物与未做事项

**产物**

- `docs/second_version_review.md`（本报告）
- `.review_tmp/`（被 `.gitignore` 忽略）：`api_flow_r2.py`、`memory_r2.py`、`debug_r2.py`、`realdata_r2.py`、`bulk_risk_r2.py`、`ui_r2.py`、`calendar_r2.py`、`cdp.py`、`mock_model_old.py`、日志与 `shots-r2/`（9 张截图）
- `data/review-20260922/`：`r2-mock.sqlite3`（Mock 实例）、`realdata.sqlite3`（真实库副本，已插入一封测试用坏邮件）、`pytest-r2.log`

**未做（有意）**

- 未点击绑定真实账号实例上的“测试连接”按钮，避免触发真实 IMAP/SMTP 登录；该路径只在代码、SSR 冒烟与 HTTP 层（未绑定返回 409）验证。
- 未调用真实 DeepSeek；真实库副本实例使用 MockModel，因此 DeepSeek 草稿质量不在本轮结论内。
- 未做压力测试；并发只做了 10 读 + 6 启动级别的小规模验证。
- 未改动任何业务代码、`.env`、用户数据库；未提交 Git。你原有的 8000/5173 服务全程未受影响（我使用的是 8010/8020 临时实例，检查结束后已关闭）。
