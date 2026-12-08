# 延迟基准 · deepseek · 2026-12-08

- 模型：`deepseek-flash`（deepseek）
- 样本：25 封
- 环境：Python 3.12.14 / Windows-10-10.0.19045-SP0

## 机器处理耗时 machine_ms（不含人工等待）

| 指标 | 毫秒 |
|---|---:|
| p50 | 1493.159 |
| p90 | 2325.478 |
| **p95** | **2379.457** |
| p99 | 2805.346 |
| 均值 | 1244.125 |
| 最小 / 最大 | 41.684 / 2937.546 |

## 节点耗时 p95（毫秒，降序）

| 节点 | p50 | p95 | 样本 |
|---|---:|---:|---:|
| `draft_reply` | 1730.341 | 2465.884 | 16 |
| `retrieve_memory` | 7.782 | 10.925 | 17 |
| `triage_email` | 0.152 | 0.575 | 25 |
| `extract_tasks` | 0.129 | 0.527 | 25 |
| `apply_memory_rules` | 0.084 | 0.255 | 17 |
| `suggest_calendar` | 0.034 | 0.226 | 16 |
| `assess_priority` | 0.052 | 0.211 | 25 |
| `plan_actions` | 0.013 | 0.022 | 25 |
| `parse_email` | 0.006 | 0.007 | 25 |
| `update_memory` | 0.003 | 0.004 | 8 |

## 按路径拆分（分离模型开销与系统开销）

| 分类 | 样本 | p50 | p95 |
|---|---:|---:|---:|
| DRAFT | 16 | 1800.409 | 2524.42 |
| ESCALATE | 1 | 63.527 | 63.527 |
| IGNORE | 3 | 56.381 | 63.686 |
| NOTIFY | 5 | 51.49 | 53.261 |

> 非 DRAFT 路径不调用模型，其耗时即纯系统开销（图执行 + SQLite 检查点写入）。

## Token 消耗

- prompt 均值：686.75（样本 16）
- completion 均值：51.438
- **每封平均合计：738.2**
- 每封成本：None（未配置单价（MEMFLOW_DEEPSEEK_PRICE_*_PER_1M 为 0））

## 分类与回退

- 分类分布：{'IGNORE': 3, 'NOTIFY': 5, 'DRAFT': 16, 'ESCALATE': 1}
- 回退：0 / 16 封草稿（0.0）

> 口径：`machine_ms` 为 `graph.start` 到首次 interrupt 的耗时，不含人工审批等待。
