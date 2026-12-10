# 留出集评测报告 · 2026-12-10

> 数据集：`docs/benchmarks/holdout_manifest.json`（seed 20261209，70 封，已冻结）
> manifest_hash：`c817da43d1a6866c`
> 标签：`docs/benchmarks/holdout_labels.json`（标注于运行任何系统输出之前）

## 1. 先读限制

1. **留出集只含两类。** 真实收件箱的 70 封全部是 `IGNORE` / `NOTIFY`
   （平台通知、交易回执、订阅提醒）。`DRAFT` / `ESCALATE` 零样本——
   这是数据分布特性，不是评测缺陷，但也意味着**本报告不能说明草稿类与高风险类的效果**。
2. 因此下表 macro-F1 只覆盖实际出现的类别：IGNORE, NOTIFY。
   把空类算进去会得到一个虚高的四分类数字，这里不做。
3. 标注者 1 人。单标注者。标注在运行任何系统输出之前完成（先标注、后评测），但标注依据与分类规则的来源同为 labeling_guide.md，因此标注者与规则并非完全独立，一致率会被高估。

## 2. 总体指标

| 指标 | 值 |
|---|---|
| 样本数 | 70 |
| 准确率 | 0.8571 |
| macro-F1（已出现类别） | 0.8565 |

## 3. 分类别指标

| 类别 | 支持 | 精确率 | 召回率 | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|---|
| IGNORE | 46 | 1.0000 | 0.8043 | 0.8916 | 37 | 0 | 9 |
| NOTIFY | 24 | 0.7188 | 0.9583 | 0.8214 | 23 | 9 | 1 |
| DRAFT | 0 | 0.0000 | 0.0000 | 0.0000 | 0 | 1 | 0 |
| ESCALATE | 0 | — | — | — | 0 | 0 | 0 |

## 4. 混淆矩阵

| 期望 / 实际 | IGNORE | NOTIFY | DRAFT | ESCALATE |
|---|---|---|---|---|
| IGNORE | 37 | 9 | 0 | 0 |
| NOTIFY | 0 | 23 | 1 | 0 |
| DRAFT | 0 | 0 | 0 | 0 |
| ESCALATE | 0 | 0 | 0 | 0 |

## 5. 风险等级

准确率：0.9143

| 等级 | 支持 | 精确率 | 召回率 | F1 |
|---|---|---|---|---|

## 6. 错分类样本（10 条）

| message_id | 主题 | 期望 | 实际 | 标注依据 |
|---|---|---|---|---|
| qq:1613480492:186 | kana_momonogi 、 yuanyuan.sayuki 和 feixie | IGNORE | NOTIFY | 社交动态推送 |
| qq:1613480492:188 | eunwo.o_c 、 babyya51 和 agneswym 有帖子 | IGNORE | NOTIFY | 社交动态推送 |
| qq:1613480492:277 | 别忘了备份你的设备 | IGNORE | NOTIFY | 产品推广 |
| qq:1613480492:296 | [油猴中文网] gnov08，欢迎加入油猴中文网！🎉🥳 | IGNORE | NOTIFY | 社区欢迎信，无行动要求 |
| qq:1613480492:305 | Get started with Microsoft Rewards | IGNORE | NOTIFY | 积分活动推广 |
| qq:1613480492:415 | 获取 ChatGPT 更新 | IGNORE | NOTIFY | 产品订阅推广 |
| qq:1613480492:464 | 规划一节简短的词汇课 | IGNORE | NOTIFY | 产品功能推广 |
| qq:1613480492:468 | 把工作笔记变成可用文档 | IGNORE | NOTIFY | 产品功能推广 |
| qq:1613480492:501 | 你的照片，经 ChatGPT 编辑 | IGNORE | NOTIFY | 产品功能推广 |
| qq:1613480492:613 | 3553451083 | NOTIFY | DRAFT | 发货延迟告知，无需操作即可继续等待 |

> 留出集 70 封全部为真实邮件，仅含 IGNORE / NOTIFY。DRAFT / ESCALATE 零样本，故本报告的 macro-F1 只覆盖实际出现的类别。

