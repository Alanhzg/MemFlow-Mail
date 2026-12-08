# 流式输出实测报告

> 更新日期：2026-12-08
> 对应阶段：阶段5 S5-前置（流式能力）
> 生成工具：`scripts/bench_latency.py --stream`

## 1. 为什么要做流式

前期实测（见 `README_v1.0.md`）发现 DeepSeek 模式下的延迟结构：

```
固定开销（网络 + 排队）  ~1150 ms   71%
输出 44 tokens × 7ms     ~308 ms    19%
prompt 590 tokens        ~155 ms    10%
```

71% 是**不可优化的固定开销**。因此"精简 Prompt"这条路的真实空间不到 10%，而**缩短用户感知到的等待**才是有效方向。

## 2. 实测对比（DeepSeek flash，50 封）

| 指标 | 非流式 | 流式 | 变化 |
|---|---:|---:|---:|
| 首字延迟 p50（TTFT） | — | **1374 ms** | — |
| 首字延迟 p95 | — | **2263 ms** | — |
| 完整耗时 p50 | 1715 ms | 1738 ms | +1.3% |
| 完整耗时 p95 | 2295 ms | — | — |

**结论：流式把用户"看到第一个字"的时间从 1715 ms 降到 1374 ms（-19.9%），代价是完整耗时略增（总时长不变，分帧传输有额外开销）。**

### 为什么收益只有 10% 而不是 24%

早期用固定 prompt 测试时 TTFT 降低 24%（1837 → 1396 ms）。换到真实邮件后降到 10%，原因：

1. 真实邮件的输出更短（44 tokens vs 测试用 59 tokens），可流式分摊的时间更少
2. 固定开销占比更高，"等待第一个 token"本身就要 1.3s

**这个差异本身就是诚实数据的一部分**：合成 benchmark 的收益会高于真实场景，不能混用。

## 3. 缓存命中的真实情况

流式路径实测捕获到 `cached_tokens`：

| 样本 | prompt tokens | cached | 命中率 |
|---|---:|---:|---:|
| 1 | 739 | 512 | 69% |
| 2 | 592 | 384 | 65% |
| 3 | 377 | 128 | 34% |

前缀缓存**确实在工作**，但如 `README_v1.0.md` 所述：**它降低的是成本，不是延迟**（实测缓存命中 84% 时延迟反而增加 227ms）。

## 4. 架构变化

新增能力（保留全部原有同步路径）：

| 层 | 新增 | 说明 |
|---|---|---|
| 模型 | `draft_stream(metadata_sink=...)` | 流式产出文本增量，元数据由模型回传 |
| 节点 | `draft_reply` 双路径 | 有 `stream_writer` 走流式，否则一次性生成 |
| 服务 | `start_stream()` | 复用/冲突规则与 `start_with_result` 完全一致 |
| HTTP | `POST /api/runs/stream` | SSE，事件类型见下 |
| 前端 | `api.startRunStream()` + 流式面板 | 节点进度 + 草稿增量渲染 |

### SSE 事件

```text
started → node* → draft_delta* → draft_done → [interrupt] → done
                                              ↘ error（异常时）
```

## 5. 关键设计决定

**① 元数据必须由模型回传，不能在节点里重算**

第一版在节点里重写了 `applied_memory_ids` 的筛选逻辑，导致与 `draft()` 不一致（多出了 policy 记忆）。改为 `metadata_sink` 参数：模型自己写回，两条路径同源。这个 bug 是被 `test_mock_draft_changes_when_relevant_memory_is_disabled` 抓到的。

**② 流式中断不重试**

增量已推送给用户，中途失败无法回收。此时推送 `draft_reset` 事件让前端清空，再退化为一次性生成。与 `draft()` 的重试策略刻意不同。

**③ `stream_options.include_usage`**

DeepSeek 流式响应默认不返回 usage。不加这个参数，流式路径的成本统计会永久缺口。

## 6. 复现

```powershell
# 流式 TTFT 对比（50 封约 100 秒）
uv run python scripts/bench_latency.py --model deepseek --emails 25 --stream
```

## 7. 已知局限

1. **TTFT 与完整耗时的关系依赖输出长度**：输出越短，流式收益越小。
2. **未测前端渲染耗时**：SSE 到达浏览器后还有 React 重渲染开销，未计入。
3. **未做并发流式**：当前逐封串行，并发下的流式行为未验证。
