# 项目交接摘要（Context Handoff）

> 更新：2026-12-10 · 分支 `s2-mail-triage` · 311 项测试通过 / 2 跳过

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
| **评测体系** | 开发集 50 + 检索 25 + 四套留出集 220 封 | macro-F1 0.9529（开发集）/ 0.9188（留出集 v4） |
| **性能基准** | 节点级耗时 + Token 统计 + 流式 TTFT | p95 69.9ms（Mock）/ 2294.6ms（DeepSeek），635.4 tokens/封 |
| **分页与摘要投影** | 列表只返回摘要，详情按需 | 响应体积 -96.3% |

## 三、已完成的三轮规划中的第 1 轮

**方案文档**：`docs/20261209_MemFlow_Mail三轮迭代实施方案_v1.0.md`

| 轮次 | 状态 | 内容 |
|---|---|---|
| **第 1 轮 消除负债** | ✅ **完成** `25991ec` | OTel 降级为可选、移除 MCP、措辞统一、技术选型说明 |
| **第 2 轮 补真需求** | ✅ **完成** | 引用溯源、目录白名单、失败路径可视化 |
| **第 3 轮 可验证数字** | 🟡 进行中（R3-1 完成） | R3-1 留出集 ✅；R3-2 旁路对照待做；R3-3 汇总表待做 |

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
| 分类 macro-F1（开发集） | 0.9529（真实 0.9259 / 合成 1.0） | `docs/benchmarks/eval_stage5_20261210.md` |
| **分类 macro-F1（留出集 v4）** | **0.9188，准确率 0.90（40 封，未查看错例）** | `docs/benchmarks/eval_holdout_v1.0.md` |
| 留出集 v1/v2/v3 | 0.8565 / 0.9074 / 0.9027 | 同上 |
| 高风险召回 | 10/10，误报 0 | 同上 |
| 响应体积降幅 | -96.3% / -72.5% / -82.0% | `docs/benchmarks/README_v1.0.md` |

## 六、下一步：第 3 轮剩余

| 编号 | 任务 | 估时 | 关键点 |
|---|---|---|---|
| R3-2 | 旁路对照 | 3h | 同一批邮件「直接生成」vs「检索后生成」，评分卡见方案附录 A。**需要人工评分** |
| R3-3 | 汇总表与简历定稿 | 1h | `results_summary_v1.0.md`，每个数字附测量方法 |

### R3-1 已完成，结论

- 四套互斥留出集（70/60/50/40），合计 220 封真实邮件
- 最终干净集 v4：准确率 0.90、macro-F1 0.9188
- **抓到 3 个开发集看不到的缺陷**：评测脚本漏传 `from`、祈使句被当请求、
  社交推送刷屏；以及 1 个安全问题：凭据失守被安静归档（高风险召回 0/1 → 1/1）
- v1/v2 已被用于定位缺陷，不再作为泛化证据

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
