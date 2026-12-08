# 延迟基准 · mock · 2026-12-08

- 模型：`mock`（mock）
- 样本：100 封
- 环境：Python 3.12.14 / Windows-10-10.0.19045-SP0

## 机器处理耗时 machine_ms（不含人工等待）

| 指标 | 毫秒 |
|---|---:|
| p50 | 59.09 |
| p90 | 67.896 |
| **p95** | **69.876** |
| p99 | 83.11 |
| 均值 | 57.643 |
| 最小 / 最大 | 39.8 / 90.599 |

## 节点耗时 p95（毫秒，降序）

| 节点 | p50 | p95 | 样本 |
|---|---:|---:|---:|
| `retrieve_memory` | 8.098 | 10.374 | 66 |
| `triage_email` | 0.152 | 0.461 | 100 |
| `apply_memory_rules` | 0.075 | 0.2 | 66 |
| `extract_tasks` | 0.085 | 0.185 | 100 |
| `assess_priority` | 0.042 | 0.123 | 100 |
| `suggest_calendar` | 0.024 | 0.12 | 65 |
| `draft_reply` | 0.032 | 0.051 | 65 |
| `plan_actions` | 0.012 | 0.013 | 100 |
| `parse_email` | 0.005 | 0.007 | 100 |
| `update_memory` | 0.003 | 0.004 | 34 |

## 按路径拆分（分离模型开销与系统开销）

| 分类 | 样本 | p50 | p95 |
|---|---:|---:|---:|
| DRAFT | 65 | 63.099 | 72.373 |
| ESCALATE | 1 | 55.354 | 55.354 |
| IGNORE | 9 | 47.218 | 56.209 |
| NOTIFY | 25 | 42.549 | 55.08 |

> 非 DRAFT 路径不调用模型，其耗时即纯系统开销（图执行 + SQLite 检查点写入）。

## Token 消耗

- prompt 均值：None（样本 0）
- completion 均值：None
- **每封平均合计：None**
- 每封成本：None（未配置单价（MEMFLOW_DEEPSEEK_PRICE_*_PER_1M 为 0））

## 分类与回退

- 分类分布：{'IGNORE': 9, 'NOTIFY': 25, 'DRAFT': 65, 'ESCALATE': 1}
- 回退：0 / 65 封草稿（0.0）

> 口径：`machine_ms` 为 `graph.start` 到首次 interrupt 的耗时，不含人工审批等待。
