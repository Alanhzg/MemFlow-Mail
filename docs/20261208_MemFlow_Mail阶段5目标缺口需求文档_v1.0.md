# **MemFlow Mail——阶段5目标缺口需求文档：MCP、可观测性与量化评测**

> 文档版本：v1.0
> 编制日期：2026-12-08
> 上游文档：`docs/20260920_MemFlow_Mail实施落地与开发路线_v1.0.md`（阶段0–4 实施基线）
> 用途：定义阶段4之后**尚未具备**的四类能力，作为阶段5开发与验收的统一依据
> 关联：`docs/20261208_MemFlow_Mail阶段5开发路线_v1.0.md`（本文件的执行拆解）

---

## **1. 文档定位**

### **1.1 为什么需要这份文档**

阶段0–4 已完成邮件处理主链路、分层记忆、HITL 审批、日历与产品前端，后端 202 项测试全部通过。但对照 2026 年 12 月主流 AI Agent 岗位的实际招聘要求，项目存在**四类结构性缺口**：

| 缺口 | 招聘方原话（真实 JD） | 当前状态 |
|---|---|---|
| 外部工具集成 | "Agent tooling, RAG pipelines"（Sierra）；"tool design"（Harvey） | 仅本地 Mock 日历 |
| 可观测性 | "Improve our observability and instrumentation to profile agent behavior, identify bottlenecks"（Harvey） | 仅产品级 `trace_events`，无工程级追踪 |
| 延迟与成本量化 | "low-latency agent execution, including caching strategies, parallel tool calls"（Harvey） | **全项目零延迟计量、零 Token 计量** |
| 评测体系 | "eval frameworks"（Sierra）；"eval harness development"（Harvey）；"Expertise with LangSmith for evaluation and monitoring"（LangChain） | 9 条分类样例 + 4 条检索样例 |

本文件把这四项定义为**可验收的工程需求**，而非简历话术。

### **1.2 本文件不负责的内容**

- 不定义阶段0–4 已有能力的实现方式（见上游文档）；
- 不涉及多用户、多租户、分布式部署（项目定位仍为单用户本机原型）；
- 不追求 SOTA 指标。**所有指标必须来自可复现的测量，禁止估算与推测**。

### **1.3 一条不可违反的原则**

> **性能与效果指标只能来自实测，不能来自设计目标倒推。**

因此本文所有指标均包含三项强制字段：**测量对象、测量方法、复现命令**。三项缺一，该指标不得写进简历或 README。

---

## **2. 当前基线（2026-12-08 实测）**

### **2.1 代码与测试基线**

| 项目 | 实测值 | 采集方式 |
|---|---:|---|
| 后端代码 | 5,591 行 Python | `find app -name "*.py" \| xargs wc -l` |
| 前端代码 | 4,020 行 TS/TSX | `find frontend/src -name "*.ts*" \| xargs wc -l` |
| 后端测试 | **202 项通过**（148 个测试函数，含参数化展开） | `uv run pytest` |
| 接口契约场景 | 41 个 | `tests/fixtures/api_contract.json` |
| HTTP 接口 | 18 个路径 | `frontend/openapi.json` |
| 数据表 | 9 张 | `repository.py` 建表语句 |
| 工作流节点 | 12 个 | `app/graph.py` |

### **2.2 真实数据基线**

`data/memflow_mail.sqlite3` 当前包含：286 封邮件、44 条运行记录、33 条审批记录、60 条记忆、2 个已绑定账户。**该库为真实联调数据，是评测与压测的样本来源，不得用于调参。**

### **2.3 已完成的性能优化（阶段4收尾）**

| 指标 | 改前 | 改后 | 降幅 | 测量方法 |
|---|---:|---:|---:|---|
| `GET /api/runs` 响应体积 | 282.4 KB | 10.3 KB | −96.3% | 真实库副本 + TestClient 实测 `resp.content` |
| 一次刷新（账户+邮件+运行+记忆） | 381.2 KB | 104.7 KB | −72.5% | 同上 |
| 六页面累计传输 | 636.6 KB | 114.6 KB | −82.0% | Chrome CDP `Network.loadingFinished` 累加 |

优化手段：运行列表改为摘要投影（不含完整 `state_json`），详情按 `thread_id` 懒取；新增 `GET /api/summary` 轻量计数接口；前端按页面加载。

### **2.4 当前明确不具备的能力**

| 能力 | 现状 | 证据 |
|---|---|---|
| MCP 协议 | 未引入 | 依赖中无 `mcp`，全项目无相关代码 |
| OpenTelemetry | 未引入 | 依赖中无 `opentelemetry-*` |
| 节点级延迟计量 | **完全缺失** | `grep -rn "perf_counter\|time.time()" app/` 零结果 |
| Token 用量采集 | **完全缺失** | `deepseek_model.py` 未读取响应中的 `usage` 字段 |
| 真实日历 | 仅 `MockCalendarProvider` | `app/providers/calendar.py` |
| 评测集规模 | 分类 9 条 / 检索 4 条 | `scripts/evaluate_quality.py` |

---

## **3. 缺口一：MCP 外部工具接入**

### **3.1 目标**

用 MCP（Model Context Protocol）替换硬编码的本地日历实现，并新增知识库检索能力，验证 Agent 能在**审批门禁**下安全调用外部系统。

### **3.2 为什么是这两个服务**

| 服务 | 对应的 Agent 能力 | 对应 JD 要求 |
|---|---|---|
| 飞书日历 | 带副作用的外部写操作 | "tool design"、"external write" |
| Notion 知识库 | 外部非结构化检索（RAG 的外部化） | "RAG pipelines"、"retrieval" |

选择依据：两者都不是"再包一层 API"那么简单——日历需要幂等与冲突检测，知识库需要引用溯源。两者合起来覆盖读写两类工具、两类失败模式。

### **3.3 功能需求**

#### **FR-MCP-01 MCP 客户端与配置**

- 引入官方 `mcp` Python SDK，实现 `McpClient`，支持 stdio 与 SSE 两种传输。
- 服务端配置从 `.env` 读取，不写死在代码里：

```dotenv
MEMFLOW_MCP_ENABLED=false
MEMFLOW_MCP_SERVERS={"feishu-calendar":{"transport":"stdio","command":"npx","args":["-y","@larksuite/mcp-server"]},"notion-kb":{"transport":"stdio","command":"npx","args":["-y","@notionhq/mcp-server"]}}
MEMFLOW_MCP_TOOL_TIMEOUT_SECONDS=15
```

- 启动时枚举工具清单并写入日志；**工具清单与代码中的白名单不一致时拒绝启动**（防止 MCP 侧新增工具绕过审批）。

#### **FR-MCP-02 日历 MCP Provider**

新增 `McpCalendarProvider`，实现现有 `CalendarProvider` 协议，**业务层零改动即可替换**：

```python
class McpCalendarProvider:
    provider_name = "mcp-calendar"

    def list_events(self, start: str | None, end: str | None) -> list[dict]: ...
    def find_free_slots(self, start: str, end: str, duration_minutes: int) -> list[dict]: ...
    def create_event(self, event: dict) -> dict: ...      # 必须经审批
    def update_event(self, event_id: str, event: dict) -> dict: ...  # 必须经审批
    def delete_event(self, event_id: str) -> dict: ...    # 必须经审批
```

要求：

- 返回结构必须通过 `CalendarEventResponse` 校验，字段缺失即视为工具失败；
- 时间统一为 ISO 8601 带偏移量，时区由 `MEMFLOW_TIMEZONE` 决定；
- 只读方法（`list_events` / `find_free_slots`）不进审批；写方法一律进审批。

#### **FR-MCP-03 知识库检索工具**

新增只读工具 `notion.search` 与 `notion.fetch_page`：

- 输入：查询串 + 可选过滤条件；
- 输出：`[{page_id, title, snippet, url, updated_at}]`；
- 单次检索最多返回 5 条，总字符数上限 6,000（防止撑爆上下文窗口）；
- 检索结果必须可作为草稿引用来源。

#### **FR-MCP-04 引用溯源**

草稿生成时，若使用了外部检索结果，`draft_metadata.sources` 必须记录引用：

```json
{
  "sources": [
    {"kind": "notion_page", "page_id": "abc123", "title": "报销制度 v3", "url": "https://..."}
  ]
}
```

- 审批页需展示"本稿引用了哪些外部文档"，与既有"记忆依据"并列；
- **未提供来源的外部事实陈述视为缺陷**，需在评测中单独统计。

#### **FR-MCP-05 外部写回执（幂等扩展）**

现有 `send_receipts` 表只覆盖发信。MCP 日历写操作同样需要幂等，因此**扩展为通用外部写回执**：

```sql
-- 迁移：ALTER TABLE send_receipts RENAME TO external_write_receipts
CREATE TABLE external_write_receipts (
    receipt_key TEXT PRIMARY KEY,   -- 形如 "{thread_id}:create_event:{event_hash}"
    kind TEXT NOT NULL,             -- send_email | calendar_create | calendar_update | calendar_delete
    account_id TEXT NOT NULL,
    target TEXT,                    -- 收件人 / event_id
    status TEXT NOT NULL,           -- in_progress | succeeded | failed_known
    result_json TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
```

规则与发信保持一致：

- 回执**在调用外部工具之前**写入 `in_progress`；
- 已成则复用，确定失败可重试，**结果未知拒绝自动重发**；
- 现有 8 项发信幂等测试必须全部继续通过（迁移不得改变语义）。

#### **FR-MCP-06 工具白名单与审批强制**

在既有 `tool_registry` 基础上新增 MCP 工具条目，并保持既有断言：

```python
# effect == "external_write" 的工具必须 requires_approval=True，否则构造期直接报错
```

- 只读工具：`effect="external_read"`，`requires_approval=False`；
- 写工具：`effect="external_write"`，`requires_approval=True`；
- 计划校验函数 `validate_action_plan` 必须在构造期拦截违规计划。

### **3.4 失败路径要求**

| 失败场景 | 系统行为 |
|---|---|
| 工具超时（>15s） | 记为 `tool_timeout`；写操作保持 `in_progress`，不自动重试 |
| 工具返回结构非法 | 记为 `tool_schema_error`，回退到未调用工具的路径 |
| MCP 服务不可用 | 启动时告警；运行期该工具标记 unavailable，不影响邮件主链路 |
| 同一审批重复提交 | 原子占用拦截，第二次返回 409（复用既有机制） |
| 回执丢失（进程崩溃） | 启动时回收 `in_progress`，转为人工确认 |

### **3.5 验收条件**

1. `MEMFLOW_MCP_ENABLED=false` 时，全量测试与阶段4 行为**完全一致**（202 项全绿）。
2. 启用 MCP 后，日历写操作必须经审批；**构造一个绕过审批的计划必须抛异常**。
3. 制造日历工具超时，审批状态返回 `in_progress` 且**不自动重发**；恢复后人工确认可继续。
4. 草稿引用了 Notion 内容时，`draft_metadata.sources` 非空，且审批页可展示来源。
5. 新增 MCP 相关测试不少于 **12 项**，覆盖读写路径、超时、schema 错误、幂等与审批强制。

---

## **4. 缺口二：OpenTelemetry 链路追踪**

### **4.1 目标**

让"一次邮件处理到底慢在哪、错在哪"可从追踪数据直接回答，而不是靠读日志猜。

### **4.2 与现有 `trace_events` 的关系（重要）**

**两者不合并、不替代。** 职责不同：

| | `trace_events` | OpenTelemetry Span |
|---|---|---|
| 服务对象 | 终端用户（审批页、执行轨迹页） | 开发者 / SRE |
| 内容 | 业务语义（分类原因、命中记忆、审批决定） | 技术时序（起止时间、耗时、错误码） |
| 存储 | SQLite `state_json` | OTLP → 追踪后端（Jaeger/Tempo） |
| 保留期 | 与运行记录同寿命 | 按追踪后端策略 |
| 关联方式 | 每条事件携带 `trace_id` | 每个 span 携带同一 `trace_id` |

落地要求：`trace_events` 每条事件新增 `trace_id` 字段，使"用户看到的时间线"与"工程追踪"可通过同一 ID 对齐。

### **4.3 功能需求**

#### **FR-TRACE-01 SDK 接入**

依赖：`opentelemetry-sdk`、`opentelemetry-exporter-otlp-proto-grpc`、`opentelemetry-instrumentation-fastapi`、`opentelemetry-instrumentation-httpx`。

- 默认**关闭**（`MEMFLOW_OTEL_ENABLED=false`），确保测试无额外开销与无网络依赖；
- 开启后通过 `OTEL_EXPORTER_OTLP_ENDPOINT` 导出；
- 采样率可配（`MEMFLOW_OTEL_SAMPLE_RATIO`，默认 1.0）。

#### **FR-TRACE-02 Span 命名与层级**

```text
mail.run                          [thread_id, account_id, classification, risk_level]
├── mail.node.parse_email
├── mail.node.triage_email
├── mail.node.extract_tasks
├── mail.node.plan_actions
├── mail.node.retrieve_memory     [memory.count, memory.top_score]        ← 仅 DRAFT/ESCALATE
├── mail.node.apply_memory_rules  [rule.elevated]                          ← 仅 DRAFT/ESCALATE
├── mail.node.assess_priority     [priority]
├── mail.node.suggest_calendar    [calendar.detected]                      ← 仅 DRAFT
├── mail.node.draft_reply
│   └── model.draft               [model.provider, model.name, tokens.prompt, tokens.completion]
├── mail.node.review_action       [approval.action, approval.status]       ← span 在 interrupt 处结束
│   └── （人工等待不计入任何 span，以 approval.wait_ms 属性记录）
├── mail.node.review_action.commit [approval.decision]                     ← resume 后开启
├── mail.node.execute_mock_action  [tool.id, tool.status]
└── mail.node.update_memory
```

**span 数量随路由不同**（实测 trace_events 记录数：DRAFT 9、ESCALATE 7、IGNORE/NOTIFY 6，均为到达审批点前）。完整 DRAFT 全流程（含 resume）共 12 个节点。验收时必须按路径分别断言，不能写死单一数字。

MCP 调用单独成 span：`mcp.tool.<tool_name>`，属性含 `mcp.server`、`mcp.ok`、`mcp.duration_ms`。

**禁止**在 span 属性中写入邮件正文、草稿全文、凭据或邮箱地址（沿用 `redact_sensitive` 规则）。

#### **FR-TRACE-03 人工等待单独成段**

审批等待不是机器耗时，必须可分离：

- `mail.run` 在 `review_action` 前结束一个 span（机器处理段）；
- resume 后开启新 span（执行段）；
- 两者通过同一 `trace_id` 关联，`approval.wait_ms` 以属性记录。

这是延迟指标不被人工等待污染的前提。

#### **FR-TRACE-04 测试可断言**

单元测试使用 `InMemorySpanExporter`，按路径分别断言（数值来自实测路由）：

| 路径 | 到达审批点的节点 span | 含 `model.draft` | 含写操作 span |
|---|---:|---|---|
| DRAFT | 10（9 已完成 + `review_action` 进行中） | 是 | resume 后是 |
| ESCALATE | 8 | 否 | resume 后是 |
| IGNORE | 6 | 否 | 否 |
| NOTIFY | 6 | 否 | 否 |

另需断言：

- 拒绝审批时**不产生**外部写 span；
- `review_action` 的 span 在 interrupt 处结束，其 `duration` 不包含人工等待时间。

### **4.4 验收条件**

1. `MEMFLOW_OTEL_ENABLED=false` 时，202 项既有测试全部通过，且**不产生任何网络请求**。
2. 开启后，DRAFT 路径到达审批点可见 10 个节点 span，resume 后补足至 12 个，父子关系正确；IGNORE 路径仅 6 个。
3. `trace_events` 中每条事件都有 `trace_id`，与追踪系统中的 trace 一致。
4. 新增追踪测试不少于 **6 项**（span 数量、层级、属性脱敏、审批分段、关闭态无副作用）。
5. 追踪不引入可测量的性能回归：开启与关闭状态下 p95 差异 < 5%（附测量方法）。

---

## **5. 缺口三：延迟基线（p50 / p95）**

### **5.1 目标**

给出**机器处理阶段**的延迟分布，且能复现。

### **5.2 指标定义（必须严格按此口径）**

```text
machine_ms        = 从 graph.invoke 开始 到 首次 interrupt 返回的耗时（不含人工审批等待）
approval_wait_ms  = 从 interrupt 到 resume 的墙钟差
end_to_end_ms     = machine_ms + approval_wait_ms
```

**简历只允许使用 `machine_ms` 的 p95**，因为它不依赖人的响应速度。`end_to_end_ms` 单列展示，不得与机器耗时混写。

### **5.3 测量方法**

新增 `scripts/bench_latency.py`：

```powershell
# Mock 模型（确定性、无网络）
uv run python scripts/bench_latency.py --model mock --emails 100 --repeat 3

# DeepSeek（真实网络与模型）
uv run python scripts/bench_latency.py --model deepseek --emails 100 --repeat 3
```

要求：

- 输入来自**真实库副本**（286 封），每封使用独立 `thread_id`；
- 输出 `docs/benchmarks/latency_<model>_<date>.json` 与 `.md`，含 p50 / p90 / p95 / p99、均值、样本数与运行环境；
- 分模型分别统计，**Mock 与 DeepSeek 数字不得混用**；
- 记录每节点耗时分位，用于定位瓶颈。

### **5.4 验收条件**

1. `bench_latency.py` 可在 5 分钟内跑完 100 封（Mock 模型）。
2. 输出文件包含 p50/p95/p99 与环境信息（Python 版本、CPU、模型名、是否 Mock）。
3. 节点级耗时占比可读：能回答"p95 里 update_memory 占多少"。
4. 基准结果写入 `docs/benchmarks/`，并在 README 引用。

> **注意**：本阶段只要求**建立基线**。优化目标在拿到基线数据后确定，不得先写"降低 40%"再去找证据。

---

## **6. 缺口四：Token 成本计量**

### **6.1 现状**

`app/deepseek_model.py` 调用 `/chat/completions` 后只取 `choices[0].message.content`，**完全忽略响应中的 `usage` 字段**。因此当前无法回答"每封邮件花多少 Token"。

### **6.2 功能需求**

#### **FR-COST-01 采集 usage**

- `DraftResult` 新增可选字段：`prompt_tokens`、`completion_tokens`、`total_tokens`；
- 解析失败或无 `usage` 时置 `None`，**不得填 0 冒充**；
- 写入 `state.draft_metadata.usage`，随运行记录持久化。

#### **FR-COST-02 计价**

`Settings` 新增：

```dotenv
MEMFLOW_DEEPSEEK_PRICE_INPUT_PER_1M=0
MEMFLOW_DEEPSEEK_PRICE_OUTPUT_PER_1M=0
```

- 默认 0（用户未配置时不臆造价格）；
- 配置后 benchmark 输出折算成本；
- 价格变动只改配置，不改代码。

#### **FR-COST-03 汇总与归因**

`bench_latency.py` 同时输出：

| 指标 | 说明 |
|---|---|
| `tokens.prompt` / `tokens.completion` | 单封均值与 p95 |
| `tokens.per_email_avg` | 每封邮件平均总 Token |
| `fallback.rate` | 回退本地模板的比例 |
| `cost.per_email` | 由配置单价折算 |

`fallback.rate` 单列的原因：它同时是**成本指标**（回退不花钱）与**可靠性指标**（回退说明模型不稳定），必须分开解读。

### **6.3 验收条件**

1. 用 Mock 模型跑基线时，`usage` 字段为 `None` 而非 0（Mock 无 Token 消耗）。
2. 用 DeepSeek 跑真实邮件，`draft_metadata.usage` 三字段均非空。
3. benchmark 输出 `tokens.per_email_avg` 与（配置单价后的）`cost.per_email`。
4. 新增测试不少于 **4 项**：usage 解析、usage 缺失、计价、回退率统计。

---

## **7. 缺口五：评测集扩容与留出集**

### **7.1 为什么必须做**

当前 `scripts/evaluate_quality.py` 输出 `precision=1.000 recall=1.000`（4 个检索样本）与 `9/9`（9 个分类样本）。**该结果不可写入简历**：样本过小且与实现共同演进，存在过拟合，且 precision=1.000 会直接引发"测试集是否自选"的质疑。

### **7.2 目标规模**

| 数据集 | 当前 | 目标 | 用途 |
|---|---:|---:|---|
| 风险分类标注集 | 9 | **50** | 分类 macro-F1、高风险召回 |
| 记忆检索标注集 | 4 | **25** | precision@k / recall@k |
| 留出邮件集（holdout） | 0 | **60–80** | 端到端效果对照，**不参与调参** |

留出集从 286 封真实邮件中划分，划分规则与随机种子必须记录，且**划分后冻结**（写入 `docs/benchmarks/holdout_manifest.json`）。

### **7.3 标注规范**

| 字段 | 取值 | 判定规则 |
|---|---|---|
| `classification` | IGNORE / NOTIFY / DRAFT / ESCALATE | 以"是否需要用户采取行动"为判据；高风险一律 ESCALATE |
| `risk_level` | low / medium / high | 涉及资金、凭据、合同、账号变更即 high |
| `expected_memory_ids` | 记忆 ID 列表 | 仅当记忆内容能直接影响回复措辞时纳入 |

两人独立标注，分歧处记录并裁决；**标注一致性（Cohen's kappa）需记录**。

### **7.4 指标口径**

```text
分类 macro-F1      = 各分类 F1 的宏平均
高风险召回率        = 判定为 high 的邮件中被正确标记的比例   ← 安全指标，目标 100%
高风险误报率        = 被误判为 high 的正常邮件比例           ← 过高会消耗用户耐心
precision@3 / recall@3 = 仅统计 evidence_group=relevant
回退率             = 模型不可用而回退本地模板的比例
带依据回复占比      = 引用了真实来源且事实正确的草稿 / 应引用草稿总数
```

**高风险召回率目标 100%**：因为分类走确定性规则（模型不参与），漏报属于规则缺陷而非模型波动，必须修复而不是记录。

### **7.5 带依据回复占比的测量协议（MCP 完成后执行）**

1. 取留出集中需要回复的邮件（预计 30–40 封）；
2. 同一模型、同一 Prompt 版本，跑两条链路：**直接生成** 与 **检索后生成**；
3. 评分卡三项，任一不满足即判错：
   - 事实无编造（与邮件原文 / 知识库内容一致）
   - 关键结论有来源支撑
   - 来源指向正确文档
4. 结果记为 `A/N → B/N`，**同时报告 N**，不得只报比例。

### **7.6 验收条件**

1. 三个数据集规模达标，标注文件入库 `tests/fixtures/eval/`。
2. `scripts/evaluate_quality.py` 输出 JSON + Markdown，含混淆矩阵与 kappa。
3. 留出集划分可复现（固定种子），并有 manifest 文件。
4. 全量评测运行时间 < 3 分钟（Mock 模型）。

---

## **8. 指标汇总与禁止事项**

### **8.1 可写入简历的指标（必须有测量方法与复现命令）**

| 指标 | 数据来源 | 允许的表述 |
|---|---|---|
| 202 项测试通过 / 8 项幂等专项 | `uv run pytest` | "全量测试通过" |
| 4 并发 → 1 次发信 | `test_concurrent_resume_sends_reply_exactly_once` | "并发审批仅发信一次（含变异验证）" |
| 响应体积 −96.3% / −82.0% | CDP 实测 | "实测下降 xx%" |
| machine p95 | `bench_latency.py` | "p95 xx ms（N 封，Mock/DeepSeek）" |
| tokens per email | 同上 | "平均 xx Token/封" |
| 高风险召回率 | 标注集 | "高风险召回 100%（N 条标注）" |

### **8.2 禁止事项**

1. **禁止把设计目标写成已实现结果。** 未测得的数字只能出现在路线文档的"目标"栏。
2. **禁止只报比例不报 N。** "9/9" 必须写成 "9/9（小规模回归集）"。
3. **禁止混用 Mock 与真实模型指标。** 两者性能不可比。
4. **禁止把 `end_to_end_ms` 当作机器延迟。** 必须说明是否含人工等待。
5. **禁止用留出集调参。** 一旦用于调参，须重新划分。

---

## **9. 风险登记**

| 风险 | 影响 | 缓解 |
|---|---|---|
| MCP 服务不稳定导致主链路受阻 | 高 | 工具失败不影响邮件处理；MCP 可整体关闭 |
| 外部工具写入无法确认结果 | 高 | 复用三态回执，结果未知拒绝重发 |
| OTel 引入性能回归 | 中 | 默认关闭；开启/关闭 p95 差异须实测 < 5% |
| DeepSeek `usage` 字段缺失 | 中 | 置 `None` 而非 0，避免污染成本统计 |
| 留出集被反复使用而失效 | 中 | 冻结 manifest，使用次数记录在案 |
| 标注成本过高 | 中 | 先做 50 + 25，宁可小但一致，不追求规模 |

---

## **10. 与上游文档的关系**

| 上游（阶段0–4） | 本文件（阶段5） |
|---|---|
| 定义主链路、记忆、HITL、日历、前端 | 定义外部工具、可观测性、量化评测 |
| 日历为 Mock Provider | 日历改由 MCP 提供服务 |
| 评测为 smoke test 级 | 评测升级为可复现基准 |
| 无延迟与成本数据 | 建立 p50/p95 与 Token 基线 |

阶段5 不修改阶段0–4 的任何既有契约；`MEMFLOW_MCP_ENABLED=false` 与 `MEMFLOW_OTEL_ENABLED=false` 时必须与阶段4 行为完全一致——这是本阶段的**回归红线**。
