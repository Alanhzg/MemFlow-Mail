# 项目交接摘要（Context Handoff）

> 更新：2026-12-10 · 分支 `s2-mail-triage` · HEAD `25991ec` · 263 项测试全绿

## 一、这是什么

**MemFlow Mail**：本地优先的个人邮件智能体。单用户单机原型。
后端 FastAPI + LangGraph + SQLite（6.4k 行），前端 React 19 + TS（4.3k 行）。

**目的**：作为简历项目，深度与广度都要站得住，且不引入"解释不清为什么加"的技术。

## 二、已完成的能力（都是资产，有具体问题支撑）

| 能力 | 关键设计 | 验证方式 |
|---|---|---|
| **HITL 架构级门禁** | 执行节点自校验批准状态；`tool_registry` 构造期断言外部写必须 `requires_approval` | 绕过路径在代码层不存在 |
| **三态审批** | `pending → processing → approved/rejected`，单条 UPDATE 的 rowcount 做原子占用 | 4 并发批准 → 1 次发信（变异验证） |
| **发信幂等** | 三态回执：已发送 / 确定失败 / 结果未知。未知时拒绝重发 | 8 项专项测试 |
| **四层记忆 + 证据分组** | relevant / general_preference / background_rule，阈值 1.25 | 检索 precision@3 0.846、recall@3 0.917 |
| **确定性分类** | 规则分类，DeepSeek 仅写草稿；限流/超时/解析失败全量回退 | 高风险召回 10/10 |
| **评测体系** | 50 条分类 + 25 条检索 + 70 封留出集（已冻结） | macro-F1 0.8845（开发集） |
| **性能基准** | 节点级耗时 + Token 统计 + 流式 TTFT | p95 69.9ms（Mock）/ 2294.6ms（DeepSeek），635.4 tokens/封 |
| **分页与摘要投影** | 列表只返回摘要，详情按需 | 响应体积 -96.3% |

## 三、已完成的三轮规划中的第 1 轮

**方案文档**：`docs/20261209_MemFlow_Mail三轮迭代实施方案_v1.0.md`

| 轮次 | 状态 | 内容 |
|---|---|---|
| **第 1 轮 消除负债** | ✅ **完成** `25991ec` | OTel 降级为可选、移除 MCP、措辞统一、技术选型说明 |
| **第 2 轮 补真需求** | ⬜ 未开始 | 引用溯源、目录白名单、失败路径可视化 |
| **第 3 轮 可验证数字** | ⬜ 未开始 | 留出集评测、旁路对照、汇总表 |

## 四、关键决策（不要推翻，已用数据论证）

| 决策 | 依据 |
|---|---|
| **不做 MCP** | LangChain 104 岗位 0 次提及；Sierra 3/200、Harvey 11/349（多为非工程岗）。单用户场景协议价值无法兑现 |
| **OTel 保留但不作为成果** | 单进程 12 节点，节点计时已够。仅留多进程扩展点，关闭态零开销 |
| **单用户原型定位** | 不加多租户/登录/Docker，加了所有基准数据失效 |
| **不用向量库** | 60 条记忆、286 封邮件，SQLite 足够 |
| **准入标准** | 每加一个技术先答「不用它会出什么具体问题」 |

**技术选型底稿**：`docs/tech_decisions_v1.0.md`（10 项技术 × 四问）

## 五、真实数据基线

| 项 | 值 | 位置 |
|---|---|---|
| Mock p50 / p95 | 59.1 / 69.9 ms | `docs/benchmarks/latency_mock_20261208.md` |
| DeepSeek p50 / p95 | 1714.9 / 2294.6 ms | `docs/benchmarks/latency_deepseek_20261208.md` |
| Token / 封 | 635.4 | 同上 |
| 流式 TTFT p50 / p95 | 1374 / 2263 ms | `docs/benchmarks/streaming_v1.0.md` |
| 分类 macro-F1（开发集） | 0.8845（真实 0.84 / 合成 1.0） | `docs/benchmarks/eval_stage5_20261209.md` |
| 高风险召回 | 10/10，误报 0 | 同上 |
| 响应体积降幅 | -96.3% / -72.5% / -82.0% | `docs/benchmarks/README_v1.0.md` |

## 六、下一步：第 2 轮

| 编号 | 任务 | 估时 | 关键点 |
|---|---|---|---|
| R2-1 | 草稿级引用溯源 | 1.5h | 新增 `draft_metadata.citations`；审批页展示「本稿依据」 |
| R2-2 | 目录白名单读取 | 1.5h | 新建 `app/local_docs.py`；`resolve()` 后校验；`../` 与符号链接逃逸测试 |
| R2-3 | 失败路径可视化 | 0.5h | 回退原因结构化，审批页与轨迹页展示 |

**R2-2 是唯一新建模块的**，其余是串联现有能力。

## 七、常用命令

```powershell
# 全量校验（ruff + pytest + typecheck + build）
powershell -ExecutionPolicy Bypass -File scripts/verify.ps1

# 含浏览器测试
powershell -ExecutionPolicy Bypass -File scripts/verify.ps1 -Full

# 评测
uv run python scripts/eval_stage5.py

# 基准
uv run python scripts/bench_latency.py --model deepseek --emails 50 --stream
```

## 八、注意事项

1. **`.env` 已配置 DeepSeek**（provider=deepseek），真实调用会消耗额度。
2. **契约快照固定注入 MockModel**，否则会跟随本地 `.env` 导致 CI 失败。
3. **`trace_events` 每条带 `trace_id`**（仅追踪启用时），关闭时不写以保持契约稳定。
4. **评测集的真实样本已脱敏**，但真实数据全是平台通知，DRAFT/ESCALATE 靠合成样本。
5. **单标注者**，无法计算 inter-annotator kappa，已在文档声明。
