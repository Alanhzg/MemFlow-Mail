# 基准数据说明

> 更新日期：2026-12-08
> 对应阶段：阶段5 S1（延迟与 Token 基线）
> 生成工具：`scripts/bench_latency.py`

## 1. 口径

```text
machine_ms        graph.invoke 开始 → 首次 interrupt 返回（不含人工审批等待）
approval_wait_ms  从 interrupt 到 resume 的墙钟差（本次未测量，需人工介入）
end_to_end_ms     machine_ms + approval_wait_ms
```

**简历只允许引用 `machine_ms` 的 p95**，因为它不依赖人的响应速度。

## 2. 当前基线（2026-12-08）

### 2.1 Mock 模型（100 封）

| 指标 | 值 |
|---|---:|
| machine_ms p50 | 59.1 ms |
| machine_ms p95 | 69.9 ms |
| machine_ms p99 | 83.1 ms |
| Token / 封 | 不适用（Mock 不调用模型） |

按路径拆分：

| 分类 | 样本 | p50 | 说明 |
|---|---:|---:|---|
| DRAFT | 65 | 63.1 ms | 含 9 节点 |
| NOTIFY | 25 | 42.5 ms | 6 节点，无模型调用 |
| IGNORE | 9 | 47.2 ms | 6 节点，无模型调用 |

### 2.2 DeepSeek（50 封，`deepseek-flash`）

| 指标 | 值 |
|---|---:|
| machine_ms p50 | 1613.7 ms |
| machine_ms p95 | 2985.5 ms |
| machine_ms p99 | 3225.8 ms |
| prompt tokens / 封 | 590.7 |
| completion tokens / 封 | 44.3 |
| **合计 tokens / 封** | **634.6** |
| 回退率 | 0 / 32 草稿（0%） |

按路径拆分：

| 分类 | 样本 | p50 | 说明 |
|---|---:|---:|---|
| DRAFT | 32 | 1886.2 ms | 含模型调用 |
| NOTIFY | 13 | 45.8 ms | 纯系统开销 |
| IGNORE | 4 | 46.6 ms | 纯系统开销 |

## 3. 关键发现：瓶颈取决于模型

把两条基线放在一起看，结论完全不同：

| | Mock | DeepSeek |
|---|---:|---:|
| 纯系统开销（非 DRAFT 路径 p50） | ~45 ms | ~46 ms |
| DRAFT 路径 p50 | 63 ms | 1886 ms |
| 模型调用占比 | 0% | **≈97%** |

**这意味着优化方向完全取决于运行模式：**

- **Mock 模式**：模型调用为零，63 ms 里有约 45 ms 是系统开销。此时优化 SQLite 检查点写入是有意义的。
- **DeepSeek 模式**：1886 ms 里有约 1840 ms 是模型调用。此时优化 SQLite 毫无意义——它只占 2.4%。

**所以「降低 p95」这个目标必须先声明是哪种模式**，否则优化会做错方向。

## 4. 系统开销的构成（profiling 实测）

对 30 次连续运行做 CPU profiling（复用同一 service 实例，排除初始化干扰）：

| 项 | 累计耗时 | 占比 |
|---|---:|---:|
| `sqlite3.Connection.execute` | 0.742 s | 46% |
| `sqlite3.Connection.commit` | 0.249 s | 16% |
| 线程创建（LangGraph executor） | 0.085 s | 5% |
| sqlite 连接建立 | 0.029 s | 2% |
| 其余（Python 逻辑、JSON 序列化等） | 0.494 s | 31% |

**SQLite 写入合计 62%**，其中主要来源是 LangGraph 在**每个节点执行后都写一次完整状态检查点**，而 `state_json` 单条约 5–11 KB。

交叉验证（同一封邮件、同一模型，仅切换 Checkpointer）：

| Checkpointer | p50 | p95 |
|---|---:|---:|
| `InMemorySaver` | 8.3 ms | 9.0 ms |
| `SqliteSaver` | 25.5 ms | 29.9 ms |

SQLite 检查点单独带来约 **17 ms/封** 的固定开销。

## 5. 由此确定的优化优先级

| 优先级 | 方向 | 前提 | 预期收益 |
|---|---|---|---|
| P0 | 减少检查点写入（批量/降频/精简状态） | Mock 或高并发场景 | 系统开销可降 50%+ |
| P1 | 模型调用优化（Prompt 精简、缓存命中） | DeepSeek 模式 | 需先看 prompt 缓存命中率 |
| P2 | 并发处理（多封并行） | 任一模模型 | 提升吞吐而非单封延迟 |

**注意**：P0 对 DeepSeek 模式几乎无收益（2.4%）。如果简历上要写"降低 p95 x%"，必须说明是在哪个模式下取得的。

## 6. 复现方式

```powershell
# Mock 基线（约 8 秒，零成本）
uv run python scripts/bench_latency.py --model mock --emails 100

# DeepSeek 基线（50 封约 70 秒，消耗约 3.2 万 tokens）
uv run python scripts/bench_latency.py --model deepseek --emails 50
```

输出写入 `docs/benchmarks/latency_<model>_<date>.{json,md}`。

**注意**：基准使用 `data/memflow_mail.sqlite3` 的副本，不会修改真实数据；但会真实调用 DeepSeek 并消耗额度。

## 7. 已知局限

1. **单封串行**：当前测的是单封端到端耗时，不含并发吞吐。并发场景需另建基准。
2. **`approval_wait_ms` 未测**：需要人工参与，本次未纳入。简历中不得把 `machine_ms` 说成"端到端"。
3. **Windows 单机**：SQLite 在 Windows 上的文件锁开销高于 Linux，迁移平台后数字会变。
4. **样本为真实库中前 N 封**：未做分层抽样，邮件长度分布可能与全量不同。
