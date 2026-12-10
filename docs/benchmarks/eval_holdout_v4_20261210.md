# 留出集评测报告 · 2026-12-10

> 数据集：`docs/benchmarks/holdout_manifest.json`（seed 20261209，70 封，已冻结）
> manifest_hash：`1b613c3ff6e3bb0d`
> 标签：`docs/benchmarks/holdout_labels.json`（标注于运行任何系统输出之前）

## 1. 先读限制

1. **留出集只含两类。** 真实收件箱的 70 封全部是 `IGNORE` / `NOTIFY`
   （平台通知、交易回执、订阅提醒）。`DRAFT` / `ESCALATE` 零样本——
   这是数据分布特性，不是评测缺陷，但也意味着**本报告不能说明草稿类与高风险类的效果**。
2. 因此下表 macro-F1 只覆盖实际出现的类别：IGNORE, NOTIFY, DRAFT。
   把空类算进去会得到一个虚高的四分类数字，这里不做。
3. 标注者 1 人。单标注者。协议：先完成全部标注，再运行一次评测，只采纳聚合指标。本集用于验证在 v1/v2/v3 上定位的缺陷修复后是否泛化。

## 2. 总体指标

| 指标 | 值 |
|---|---|
| 样本数 | 40 |
| 准确率 | 0.9000 |
| macro-F1（已出现类别） | 0.9188 |

## 3. 分类别指标

| 类别 | 支持 | 精确率 | 召回率 | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|---|
| IGNORE | 28 | 1.0000 | 0.8571 | 0.9231 | 24 | 0 | 4 |
| NOTIFY | 10 | 0.7143 | 1.0000 | 0.8333 | 10 | 4 | 0 |
| DRAFT | 2 | 1.0000 | 1.0000 | 1.0000 | 2 | 0 | 0 |
| ESCALATE | 0 | — | — | — | 0 | 0 | 0 |

## 4. 混淆矩阵

| 期望 / 实际 | IGNORE | NOTIFY | DRAFT | ESCALATE |
|---|---|---|---|---|
| IGNORE | 24 | 4 | 0 | 0 |
| NOTIFY | 0 | 10 | 0 | 0 |
| DRAFT | 0 | 0 | 2 | 0 |
| ESCALATE | 0 | 0 | 0 | 0 |

## 5. 风险等级

准确率：0.9250

| 等级 | 支持 | 精确率 | 召回率 | F1 |
|---|---|---|---|---|

## 6. 错分类样本（4 条）

| message_id | 主题 | 期望 | 实际 | 标注依据 |
|---|---|---|---|---|
| qq:1613480492:177 | roses_are_rosie 、 sound_of_coups 和 seoul | IGNORE | NOTIFY | 社交动态推送 |
| qq:1613480492:182 | miaomi315 、 bunniennami 和 agneswym 有帖子 | IGNORE | NOTIFY | 社交动态推送 |
| qq:1613480492:192 | roses_are_rosie 、 babyya51 和 agneswym 有帖 | IGNORE | NOTIFY | 社交动态推送 |
| qq:1613480492:306 | Your Cashback Update | IGNORE | NOTIFY | 返现活动推广 |

> 留出集 70 封全部为真实邮件，仅含 IGNORE / NOTIFY。DRAFT / ESCALATE 零样本，故本报告的 macro-F1 只覆盖实际出现的类别。

