# **MemFlow Mail——阶段5开发路线：可观测性、MCP 与量化评测**

> 文档版本：v1.0
> 编制日期：2026-12-08
> 输入：`docs/20261208_MemFlow_Mail阶段5目标缺口需求文档_v1.0.md`
> 上游：`docs/20260920_MemFlow_Mail实施落地与开发路线_v1.0.md`（阶段0–4，已完成）
> 用途：把阶段5的四类缺口拆成可独立验收的工作单元

---

## **1. 路线设计原则**

### **1.1 先测量，后优化**

顺序被刻意设计为：**S1 建立基线 → S2–S4 增加能力 → S5 复测对比**。

原因：现在没有任何延迟与 Token 数据。如果先优化再测，就无法证明优化有效；如果先写"降低 40%"再找证据，就是倒推。**必须先有 before，才能谈 after。**

### **1.2 每个阶段结束时系统必须可运行**

不允许出现"阶段进行中，主链路暂时不可用"的状态。所有新能力通过开关控制，默认关闭时与阶段4 完全一致。

### **1.3 回归红线**

每次提交必须满足：

```powershell
powershell -ExecutionPolicy Bypass -File scripts/verify.ps1
# ruff + 202 项 pytest + typecheck + build 全绿
```

新增能力若导致既有 202 项测试中任一项失败，**优先修复而非修改测试**。修改测试需在提交信息中说明理由。

---

> **⚠️ 本文件的 S4（MCP 接入）计划已作废。**
> 2026-12-09 的 JD 调研发现 MCP 在 LangChain 104 个在招岗位中出现 0 次，
> 国内仅列为加分项；单用户场景下协议价值无法兑现。后续计划改见
> `docs/20261209_MemFlow_Mail三轮迭代实施方案_v1.0.md`。
> S1 / S2 / S3 的已完成内容不受影响。

---

## **2. 阶段总览**

| 阶段 | 主题 | 核心产出 | 预估 | 依赖 |
|---|---|---|---:|---|
| **S1** | 延迟与 Token 基线 | `bench_latency.py`、p50/p95、Token/封 | 1 天 | 无 |
| **S2** | 评测集扩容 | 50 分类 + 25 检索 + 留出集、混淆矩阵 | 2 天 | S1（复用采样） |
| **S3** | OpenTelemetry | 12 节点 span、`trace_id` 对齐 | 2 天 | S1（复用计时） |
| **S4** | MCP 接入 | 日历 + 知识库、外部写回执、引用溯源 | 4 天 | S2（效果对照需要评测集） |
| **S5** | 效果复测与收尾 | 前后对照、README、简历数字 | 1 天 | S1–S4 |

**合计约 10 个工作日。** S3 与 S4 无相互依赖，可并行；S2 与 S4 的评测部分强耦合，必须串行。

### **2.1 实际进度**

| 阶段 | 状态 | 完成时间 | 提交 |
|---|---|---|---|
| S1 延迟与 Token 基线 | ✅ 完成 | 2026-12-08 17:25 | `bbcbc3d` |
| S1+ 流式输出（原计划外） | ✅ 完成 | 2026-12-08 18:20 | `7775803`、`ab369a7` |
| S2 评测集扩容 | ✅ 完成 | 2026-12-09 13:40 | `dbaba3b` |
| S3 OpenTelemetry | ✅ 完成 | 2026-12-09 14:55 | `976cc4a` |
| ~~S4 MCP 接入~~ | ❌ **已取消**（见顶部说明） | — | — |
| S5 效果复测 | ⬜ 未开始 | — | — |

### **2.2 已完成的开发记录**

按时间倒序。每条都注明**做了什么**、**完成时间**与**可验证的结果**。

#### 2026-12-09 14:55 · S3 OpenTelemetry 链路追踪

- **做了什么**：
  - 新增 `app/telemetry.py`，默认关闭；关闭时 `_tracer = None`，不初始化 exporter、不开网络连接。
  - span 层级 `mail.run`（triage/execute 两段）→ `mail.node.<name>` → `model.draft`。
  - `trace_events` 启用时写入 `trace_id`，关闭时不写。
  - `docker-compose.yml` 提供本地 Jaeger。
  - 4 个配置项，`MEMFLOW_OTEL_ENABLED` 默认 false。
- **结果**：11 项测试全绿；OTLP 导出实测（本地监听收到 82 字节）；
  DRAFT 路径 10 个节点 span、IGNORE 无 model span。
- **关键设计**：`mail.run` 在 `review_action` 前结束，`resume` 后另起一段——
  否则 duration 会包含人工审批时间，延迟数据全部作废。
- **修正**：流式分支原用 `__enter__/__exit__` 手动管理 span，异常路径会泄漏，改用 `ExitStack`。

#### 2026-12-09 13:40 · S2 评测集扩容

- **做了什么**：
  - 写标注判据 `docs/benchmarks/labeling_guide.md`（4 条边界规则 + 标注纪律）。
  - 新增 `scripts/build_eval_set.py`：真实样本按域名分层抽样并**脱敏**存储，
    合成样本补 DRAFT/ESCALATE；留出集固定种子冻结并记录哈希。
  - 分类集 50 条（real 25 + synthetic 25，四类齐全）；检索集 25 条（含 5 条反例）；
    留出集 70 封（seed 20261209）。
  - 新增 `scripts/eval_stage5.py`：混淆矩阵、per-class P/R/F1、macro-F1、
    按来源分列、precision@3 / recall@3、不一致明细。
  - 新增 `tests/test_eval_set.py` 10 项自检（规模、脱敏、判据编号、哈希冻结、
    评估器不虚报满分、无样本返回 null）。
- **结果**：
  - 分类 准确率 **0.64**、macro-F1 **0.6287**
  - 真实样本 **0.44**（macro-F1 0.391）／合成样本 0.84
  - 检索 precision@3 **0.846**、recall@3 **0.917**，反例 5/5 正确
- **发现三类真实缺陷**（详见 `docs/benchmarks/eval_set_v1.0.md` §4）：
  1. 分类器过度依赖邮件头 → 真实邮件 14/25 误判为 DRAFT（IGNORE 召回仅 0.25）
  2. 反诈提醒被判 DRAFT（违反判据规则 D）
  3. 发票/税号变更未触发高风险（违反规则 A，**安全相关**）
- **说明**：单标注者，未计算 inter-annotator kappa；不用「系统 vs 人工」冒充。

#### 2026-12-08 18:20 · 补充流式面板截图

- **做了什么**：`npm run test:e2e` 增加流式断言（进度面板出现 → 处理完成后消失），并将截图归档到 `docs/assets/stream.png`。
- **结果**：e2e 覆盖 6 个场景，包括流式。
- **提交**：`ab369a7`

#### 2026-12-08 18:18 · 流式输出（SSE）

- **做了什么**：
  - `DeepSeekModel.draft_stream()` 走 `stream_options.include_usage`，在最后一帧解析 usage。
  - `MockModel.draft_stream()` 按句切分，让 Mock 与真实模型走同一代码路径。
  - `nodes.draft_reply` 双路径：有 `stream_writer` 走流式，否则一次性生成。
  - `service.start_stream()`，复用/冲突规则与 `start_with_result` 完全一致。
  - `POST /api/runs/stream` 返回 SSE，事件链 `started → node* → draft_delta* → draft_done → [interrupt] → done`。
  - 前端流式面板：节点进度、草稿增量渲染、实时首字耗时。
- **为什么改方向**：原计划「优化 Prompt 降延迟」经实测证伪（见 §2.3）。
- **结果**：TTFT p50 **1374 ms**、p95 **2263 ms**；用户感知等待从 1715 ms 降至 1374 ms（**-19.9%**）。227 项测试通过。
- **提交**：`7775803`

#### 2026-12-08 17:25 · 节点计时与延迟基准

- **做了什么**：
  - 新增 `app/timing.py`，在图构建层为 12 个节点统一注入计时，写入 `trace_events[].elapsed_ms`；`nodes.py` 未改动一行。
  - 新增 `scripts/bench_latency.py`，从真实库副本取样本，输出 p50/p90/p95/p99、节点级分位、Token 消耗、回退率，并按分类拆分。
  - 修复自写统计 bug：Mock 模式下 provider 天然为 `mock`，曾被误判为 100% 回退。
- **结果**：
  - Mock（100 封）：p50 **59.1 ms**、p95 **69.9 ms**
  - DeepSeek（50 封）：p50 **1613.7 ms**、p95 **2985.5 ms**、**634.6 tokens/封**、回退率 0%
  - Profiling 定位：SQLite 检查点写入占系统开销 **62%**
- **提交**：`bbcbc3d`

#### 2026-12-08 17:07 · 契约快照固定 Mock 模型

- **做了什么**：契约测试此前跟随本地 `.env` 选择模型，本地为 deepseek 时快照记录了具体 usage 值，而 CI 无 `.env` 走 Mock，形状不一致必然失败。改为显式注入 `MockModel`。
- **结果**：有 `.env` 与无 `.env` 两种环境均通过；该问题仅 CI 能发现。
- **提交**：`40a080d`

#### 2026-12-08 17:04 · 采集 DeepSeek Token 用量与计价

- **做了什么**：
  - 新增 `TokenUsage` 模型，随 `DraftResult` 返回并写入 `draft_metadata.usage`。
  - **缺失即 `None` 不填 0**：Mock 与本地回退不消耗 Token，记 0 会让「未调用模型」看起来像「没花钱」。
  - 新增按百万 Token 的计价配置，未配置时 `estimate_cost()` 返回 `None`。
  - `draft_metadata` 改为强类型，usage 结构进入 OpenAPI，前端类型自动同步。
- **结果**：真实调用实测 `prompt=182`、`completion=42`、`total=224`。新增 12 项测试（含 4 种缺失情形），变异验证确认 `None` 规则有效。
- **提交**：`66e85ab`

#### 2026-12-08 16:37–16:50 · 阶段五文档与 CI 建立

- **做了什么**：
  - 新增阶段5目标缺口需求文档与开发路线文档（`8ca2b04`）。
  - 建立 CI：Windows runner 上跑 ruff → pytest → typecheck → build（`2b39831`）。
  - 修复 CI 三处配置问题：action 版本升级到 v5 消除 Node 20 告警（`72ad09a`）、`setup-uv@v10` 浮动 tag 不存在导致失败（`1bd3347`）、改为固定 `v10.4.2`（`fcbc06f`）。
- **结果**：CI 全程 1m39s，12 个步骤全绿，零 annotation。
- **提交**：`8ca2b04`、`2b39831`、`72ad09a`、`1bd3347`、`fcbc06f`

### **2.3 S1 的关键结论：优化方向取决于运行模式**

把两条基线放在一起，结论完全不同：

| | Mock | DeepSeek |
|---|---:|---:|
| 纯系统开销（非 DRAFT 路径 p50） | ≈45 ms | ≈46 ms |
| DRAFT 路径 p50 | 63 ms | 1886 ms |
| 模型调用占比 | 0% | **≈97%** |

**这意味着「降低 p95」必须先声明运行模式**，否则优化方向会做错：

- Mock 模式下，63 ms 里有约 45 ms 是系统开销（SQLite 检查点写入占 62%），此时优化检查点有意义。
- DeepSeek 模式下，1886 ms 里有约 1840 ms 是模型调用，优化 SQLite 毫无意义（仅占 2.4%）。

进一步对 DeepSeek 延迟做拆解与三项对照实验：

| 实验 | 结果 | 结论 |
|---|---|---|
| 前缀缓存命中 84% | 延迟 2045 ms（未命中时 1818 ms） | **缓存省成本，不省延迟** |
| prompt 40 → 2515 tokens | 1152 → 1508 ms | **prompt 长度几乎不是变量** |
| 输出 20 → 300 tokens | 1911 → 3259 ms | **约 7 ms/输出 token，是主变量** |

固定开销约 **1150 ms**（网络 + 排队），占 71%，不可优化。因此「精简 Prompt」的真实空间 < 10%，改为缩短**用户感知**等待（流式）。

> 这一结论直接改变了 S1 之后的计划：原设想的「Prompt 优化降 p95」被证伪，替换为流式输出。

---

## **3. S1：延迟与 Token 基线（必须最先做）**

### **3.1 目标**

在**不改变任何业务逻辑**的前提下，拿到当前系统的真实性能基线。

### **3.2 任务**

| # | 任务 | 交付物 |
|---|---|---|
| S1-1 | 图节点计时：在 `graph.invoke` 外层与每个节点包裹计时，写入 `trace_events[].elapsed_ms` | `app/timing.py` |
| S1-2 | DeepSeek 采集 `usage`：解析 `prompt_tokens` / `completion_tokens`，写入 `DraftResult` 与 `draft_metadata.usage` | `app/deepseek_model.py`、`app/schemas.py` |
| S1-3 | 计价配置：`MEMFLOW_DEEPSEEK_PRICE_INPUT_PER_1M` / `..._OUTPUT_...`，默认 0 | `app/settings.py` |
| S1-4 | 压测脚本：真实库副本 + 100 封 + 重复 3 次，输出 p50/p90/p95/p99 与节点分位 | `scripts/bench_latency.py` |
| S1-5 | 基准归档：结果写入 `docs/benchmarks/`，README 引用 | 报告文件 |

### **3.3 关键实现约定**

**计时不得侵入业务逻辑。** 采用装饰器包裹节点函数，不改 `nodes.py` 内部实现：

```python
# app/timing.py
def timed_node(fn):
    @wraps(fn)
    def wrapper(state, *args, **kwargs):
        started = perf_counter()
        try:
            result = fn(state, *args, **kwargs)
        finally:
            elapsed = (perf_counter() - started) * 1000
        # 追加到结果里的 trace_events（不覆盖节点已有事件）
        return attach_elapsed(result, fn.__name__, elapsed)
    return wrapper
```

**Mock 与 DeepSeek 必须分开统计。** Mock 无网络与 Token 消耗，其延迟只反映本机计算；两者混淆会让数字毫无意义。

### **3.4 验收**

1. `bench_latency.py --model mock --emails 100` 5 分钟内完成，输出 `machine_ms` 的 p50/p95/p99。
2. `deepseek_model.py` 在真实调用后，`draft_metadata.usage.prompt_tokens` 非空。
3. Mock 场景下 `usage` 为 `None`（不是 0）。
4. 既有 202 项测试全绿——**计时不得改变任何返回值语义**。
5. 新增测试 ≥ 4 项：`usage` 解析、`usage` 缺失、计价换算、回退率统计。

### **3.5 这一阶段结束后你能写进简历的数字**

- 机器处理 p95（Mock / DeepSeek 分列）
- 平均 Token/封
- 回退率

---

## **4. S2：评测集扩容**

### **4.1 目标**

把 `9/9` 与 `4/4` 从"smoke test"升级为"可复现基准"，并冻结一份**不参与调参**的留出集。

### **4.2 任务**

| # | 任务 | 交付物 |
|---|---|---|
| S2-1 | 分类标注集扩至 50 条，覆盖 4 分类 × 高风险/正常 | `tests/fixtures/eval/classification.jsonl` |
| S2-2 | 检索标注集扩至 25 条（含 5 条反例：应当无召回） | `tests/fixtures/eval/retrieval.jsonl` |
| S2-3 | 留出集划分：从 286 封中取 70 封，固定种子，冻结清单 | `docs/benchmarks/holdout_manifest.json` |
| S2-4 | 评估器升级：macro-F1、混淆矩阵、precision@3；记录标注者数量 | `scripts/eval_stage5.py` |
| S2-5 | 报告输出：JSON + Markdown 双格式 | `docs/benchmarks/eval_<date>.md` |

### **4.3 标注纪律**

- 分类判据写死在 `docs/benchmarks/labeling_guide.md`，标注时只能查该文件；
- 先标注、后看系统输出，**禁止先跑系统再"确认"标注**；
- 分歧条目单独列出，不强行统一，作为 kappa 的分母。

### **4.4 验收**

1. 三个数据集规模达标，且 `holdout_manifest.json` 含种子与文件哈希。
2. `eval_stage5.py` 输出混淆矩阵；当前只有一位标注者，报告中声明无法计算标注者间 kappa。
3. 留出集文件被标记为 `frozen: true`，脚本检测到调参后复用即告警。
4. 全量评测 < 3 分钟（Mock）。

### **4.5 这一阶段的诚实表述**

> 扩容后仍可能得到"不如 9/9 好看"的结果。这是**正常且必要**的——小样本 100% 说明样本太简单，不是系统太强。真实数字即使更低，也更有说服力。

---

## **5. S3：OpenTelemetry 链路追踪**

### **5.1 目标**

让"慢在哪、错在哪"可以从追踪数据直接读出，并让 `trace_events` 与 span 通过 `trace_id` 对齐。

### **5.2 任务**

| # | 任务 | 交付物 |
|---|---|---|
| S3-1 | 依赖与开关：`opentelemetry-*` + `MEMFLOW_OTEL_ENABLED`（默认 false） | `pyproject.toml`、`app/settings.py` |
| S3-2 | Tracer 初始化：OTLP gRPC 导出 + 采样率配置 | `app/telemetry.py` |
| S3-3 | 节点 span：`mail.node.<name>`，父 span 为 `mail.run` | `app/telemetry.py` + `graph.py` 包裹 |
| S3-4 | 模型 span：`model.draft`，携带 Token 属性（复用 S1 的 usage） | `app/telemetry.py` |
| S3-5 | 审批分段：`review_action` 前后各一段，`approval.wait_ms` 记属性 | `app/service.py` |
| S3-6 | `trace_id` 回填：`trace_events` 每条事件写入当前 trace_id | `app/nodes.py` |
| S3-7 | 本地追踪后端：`docker-compose.yml` 起 Jaeger，一键查看 | `docker-compose.yml` |
| S3-8 | 测试：`InMemorySpanExporter` 断言 span 数量与层级 | `tests/test_telemetry.py` |

### **5.3 关键实现约定**

**关闭时必须零开销。** 未启用时不注册任何 instrumentation，使用 OpenTelemetry 的 no-op tracer：

```python
# 未启用时 tracer 为 NoOpTracer，span 创建为空操作，无网络、无序列化
```

**属性脱敏强制。** span 属性写入前必须过一遍 `redact_sensitive`；新增测试断言 span 中不含邮箱地址。

**不替代 `trace_events`。** 两者共存：`trace_events` 仍是审批页与执行轨迹页的数据源。

### **5.4 验收**

1. `MEMFLOW_OTEL_ENABLED=false`：202 项既有测试全绿，且**无任何新增网络请求**（用 `httpx` mock 断言）。
2. 按路径断言 span 数：DRAFT 到审批点 10 个、ESCALATE 8 个、IGNORE/NOTIFY 各 6 个（数值来自实测 trace_events），resume 后 DRAFT 补足至 12 个。
3. 一次 ESCALATE 流程**不产生** `model.draft` span（不生成草稿）。
4. 拒绝审批时**不产生**外部写 span。
5. 开启 / 关闭两种状态下 p95 差异实测 < 5%。
6. 新增测试 ≥ 6 项。

### **5.5 这一阶段结束后你能写进简历的内容**

- 全链路追踪：DRAFT 路径 12 节点 span，覆盖模型调用与工具调用（按路由分别为 10/8/6 个）
- 人工等待与机器耗时分离统计
- 可定位具体节点的 p95 瓶颈

> **注意**：节点数随路由变化（DRAFT 12 / ESCALATE 10 / IGNORE 6），对外表述时应说明"12 节点工作流"指的是图定义，而非单次执行都跑满 12 个。

> **诚实提示**：如果基线（S1）已经说明瓶颈在某节点，S3 的价值在于**验证**而非"发现"。不要写成"通过 trace 发现了瓶颈"——除非你真的从追踪里看出了基线数据看不出的东西。

---

## **6. S4：MCP 接入**

### **6.1 目标**

用 MCP 提供日历与知识库能力，验证 Agent 在审批门禁下安全调用外部系统，并让草稿可溯源。

### **6.2 任务拆分**

| # | 任务 | 交付物 | 依赖 |
|---|---|---|---|
| S4-1 | MCP 客户端：stdio/SSE、工具枚举、超时控制 | `app/mcp/client.py` | — |
| S4-2 | 工具清单校验：代码白名单 ≠ 服务清单 → 拒绝启动 | `app/mcp/registry.py` | S4-1 |
| S4-3 | 回执表迁移：`send_receipts` → `external_write_receipts` | 迁移脚本 + `repository.py` | — |
| S4-4 | `McpCalendarProvider`：实现既有 Protocol | `app/providers/mcp_calendar.py` | S4-1 |
| S4-5 | 知识库工具：`notion.search` / `notion.fetch_page` | `app/mcp/notion.py` | S4-1 |
| S4-6 | 工具注册表扩展：`external_read` / `external_write` | `app/tool_registry.py` | S4-4, S4-5 |
| S4-7 | 引用溯源：`draft_metadata.sources` + 审批页展示 | `nodes.py`、`ApprovalList.tsx` | S4-5 |
| S4-8 | 失败路径：超时、schema 错误、服务不可用 | 各层错误处理 | S4-1 |
| S4-9 | 测试：读写路径、超时、幂等、审批强制 | `tests/test_mcp.py` | S4-1~S4-8 |

### **6.3 回执表迁移的风险控制**

这是本阶段唯一涉及**数据迁移**的改动，8 项既有幂等测试是安全网：

```sql
-- 迁移顺序固定，不可调整
ALTER TABLE send_receipts RENAME TO external_write_receipts;
ALTER TABLE external_write_receipts ADD COLUMN kind TEXT NOT NULL DEFAULT 'send_email';
ALTER TABLE external_write_receipts ADD COLUMN target TEXT;
```

- 迁移在 `_initialize()` 中幂等执行（检测表是否存在）；
- 迁移后立即跑 `tests/test_send_idempotency.py`（8 项），全绿才算通过；
- 旧库升级后 `kind` 默认 `send_email`，语义不变。

### **6.4 审批强制的验证方式（必须做反向验证）**

不仅测试"审批后能调用"，更要测试"**不审批无法调用**"：

```python
def test_external_write_without_approval_is_rejected():
    # 构造一个 effect=external_write 且 requires_approval=False 的工具定义
    with pytest.raises(ValueError):
        build_action_plan(...)   # 必须在构造期报错，而不是运行期
```

这条测试的价值高于任何正向用例——它证明门禁不是靠自觉。

### **6.5 验收**

1. `MEMFLOW_MCP_ENABLED=false`：202 项既有测试 + 新增测试全绿，行为与阶段4 一致。
2. 开启后日历写操作必须经审批；绕过审批的计划**构造期抛异常**。
3. 工具超时：写操作保持 `in_progress`，不自动重发；回执可人工确认。
4. 草稿引用 Notion 内容时 `draft_metadata.sources` 非空，审批页可见。
5. 8 项发信幂等测试迁移后全部通过。
6. 新增 MCP 测试 ≥ 12 项。

---

## **7. S5：效果复测与收尾**

### **7.1 目标**

用同一套方法测"做完之后"，与 S1/S2 的基线形成对照。

### **7.2 任务**

| # | 任务 | 产出 |
|---|---|---|
| S5-1 | 延迟复测：同机器、同参数，对比 S1 基线 | `docs/benchmarks/latency_after_<date>.md` |
| S5-2 | 效果复测：留出集上「直接生成 vs 检索后生成」 | `docs/benchmarks/grounding_<date>.md` |
| S5-3 | 失败矩阵：工具超时 / 回执丢失 / 重复审批的验证结果 | 报告章节 |
| S5-4 | README 更新：能力、指标、复现命令 | `README.md` |
| S5-5 | 简历描述定稿：只用实测数字 | 本文件 §9 |

### **7.3 对照表模板（S5 交付格式）**

| 指标 | 基线（S1/S2） | 现状（S5） | 变化 | 测量方法 | 样本量 |
|---|---:|---:|---:|---|---:|
| machine p50（Mock） | **59.1 ms** | 待测 | — | `bench_latency.py` | 100 |
| machine p95（Mock） | **69.9 ms** | 待测 | — | 同上 | 100 |
| machine p50（DeepSeek） | **1613.7 ms** | 待测 | — | 同上 | 50 |
| machine p95（DeepSeek） | **2985.5 ms** | 待测 | — | 同上 | 50 |
| 纯系统开销（非 DRAFT p50） | **≈46 ms** | 待测 | — | 同上，按路径拆分 | 17 |
| 平均 Token/封 | **634.6** | 待测 | — | 同上 | 32 |
| 分类 macro-F1 | 待测 | 待测 | — | `evaluate_quality.py` | 50 |
| 高风险召回 | 待测 | 待测 | — | 同上 | 50 |
| 带依据回复占比 | 待测 | 待测 | — | §7.5 协议 | 30–40 |
| 回退率 | **0%**（32 草稿） | 待测 | — | `bench_latency.py` | 32 |

> **S1 已完成（2026-12-08）**，基线明细见 `docs/benchmarks/README_v1.0.md`。
> 关键结论：Mock 模式下系统开销占主导（SQLite 检查点写入 62%），DeepSeek 模式下模型调用占 97%。
> **「降低 p95」必须先声明运行模式**，否则优化方向会做错。

**「待测」不是占位符，是待填的真实空位。** 全部填满后，这些数字才可以进简历。

---

## **8. 里程碑与检查点**

| 检查点 | 判定标准 | 状态 | 不通过的处置 |
|---|---|---|---|
| M1（S1 完成） | 拿到 p95 与 Token/封，既有测试全绿 | ✅ **2026-12-08 17:25 通过**（227 项全绿） | 不进入 S2 |
| M2（S2 完成） | 数据集达标、留出集冻结、标注局限已声明 | ✅ **2026-12-09 通过**（kappa 因单标注者未计算，已声明） | 不进入 S4 |
| M3（S3 完成） | 关闭态零开销、开启态 span 结构正确 | ✅ **2026-12-09 通过**（11 项测试 + OTLP 实测导出） | 可先做 S4，S3 挂起 |
| M4（S4 完成） | 审批强制反向验证通过、8 项幂等测试全绿 | ⬜ 未开始 | 不进入 S5 |
| M5（S5 完成） | 对照表全部填满、README 与简历数字一致 | ⬜ 未开始 | 不对外投递 |

---

## **9. 简历数字产出对照（本路线的最终目的）**

| 简历条目 | 由哪个阶段产出 | 当前状态 | 实测值 |
|---|---|---|---|
| MCP 接入 2 个外部服务 | S4 | 未开始 | — |
| 带依据回复占比 A/N → B/N | S4 + S5 | 未开始 | — |
| OpenTelemetry 12 节点追踪 | S3 | 未开始 | — |
| machine p95（Mock） | S1 | ✅ **已有基线** | **69.9 ms**（100 封） |
| machine p95（DeepSeek） | S1 | ✅ **已有基线** | **2294.6 ms**（50 封） |
| Token/封 | S1 | ✅ **已有基线** | **635.4** |
| 流式首字延迟 TTFT | S1+ | ✅ **已有实测** | **p50 1374 ms / p95 2263 ms** |
| 用户感知等待降低 | S1+ | ✅ **已有实测** | **1715 → 1374 ms（-19.9%）** |
| 分类 macro-F1（N=50） | S2 | 已复测 | 开发集 0.6287 → **0.8845**；真实样本 0.44 → **0.84**；误入 DRAFT 由 16 封降至 **2 封**，剩余 4 条均为推广内容漏判 |
| 高风险召回（10 条合成高风险样本） | S2 | 已复测 | 9/10 → **10/10**；50 条开发样本中高风险误报 **0** 封 |
| 227 项测试 / 8 项幂等 | 已完成 | ✅ 可写 | 227 项 |
| 响应体积 −96.3% / −82.0% | 已完成 | ✅ 可写 | 282.4→10.3 KB 等 |
| 4 并发 → 1 次发信 | 已完成 | ✅ 可写 | 变异验证通过 |

**结论：现在能投的版本包含 8 行**（最后三行 + S1/S1+ 的五项基线）。

**但注意口径**：S1 的数字是**基线（before）**，不是「优化后」的结果。简历上应写成：

> 机器处理 p95 69.9 ms（Mock）/ 2294.6 ms（DeepSeek，50 封真实邮件实测），平均 635.4 Token/封；流式输出将首字延迟降至 1374 ms（-19.9%）。

**不得**写成「p95 从 A 降至 B」，因为 S5 的前后对照尚未进行。

---

## **10. 不做的事（防止范围蔓延）**

| 不做 | 理由 |
|---|---|
| 多租户 / 登录注册 | 项目定位为单用户原型，引入后所有指标失去可比性 |
| PostgreSQL / 向量数据库迁移 | 286 封邮件与 60 条记忆不需要；迁移会推倒 S1 基线 |
| Kubernetes / 消息队列 | 单进程原型无此需求，属于技术堆砌 |
| 多 Agent 协作 | 当前 12 节点单图已能表达决策路径，多 Agent 会稀释"审批门禁"这一核心卖点 |
| 前端大改 | 阶段4 前端已满足展示需求，S4 只需加"引用来源"区块 |

---

## **11. 立即可以开始的第一步**

S1 已于 2026-12-08 完成（见 §2），基线数据在 `docs/benchmarks/README_v1.0.md`。

**以下保留 S2 的初始实施步骤；该阶段已完成，以上复测结果来自开发集。**

```powershell
# 1. 确认基线仍可用
powershell -ExecutionPolicy Bypass -File scripts/verify.ps1 -Full

# 2. S2-1：把 RISK_CASES 从 9 条扩到 50 条
#    标注判据先写进 docs/benchmarks/labeling_guide.md，标注时只能查该文件
# 3. S2-3：从 286 封真实邮件中划 70 封留出集，固定随机种子并冻结清单
```

S2 不依赖外部服务与 API 额度，但**需要人工标注**。它同时也是 S4「带依据回复占比」的前置条件——没有冻结的留出集，那个数字就测不出来。
