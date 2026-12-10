# 留出集评测报告 · 2026-12-10

> 数据集：`docs/benchmarks/holdout_manifest.json`（seed 20261209，70 封，已冻结）
> manifest_hash：`2862a5ad4af3677c`
> 标签：`docs/benchmarks/holdout_labels.json`（标注于运行任何系统输出之前）

## 1. 先读限制

1. **留出集只含两类。** 真实收件箱的 70 封全部是 `IGNORE` / `NOTIFY`
   （平台通知、交易回执、订阅提醒）。`DRAFT` / `ESCALATE` 零样本——
   这是数据分布特性，不是评测缺陷，但也意味着**本报告不能说明草稿类与高风险类的效果**。
2. 因此下表 macro-F1 只覆盖实际出现的类别：IGNORE, NOTIFY, DRAFT, ESCALATE。
   把空类算进去会得到一个虚高的四分类数字，这里不做。
3. 标注者 1 人。单标注者。协议：先完成全部标注，再运行一次评测，只采纳聚合指标，不查看单条错例。因此该数字不含针对本集的事后调参。

## 2. 总体指标

| 指标 | 值 |
|---|---|
| 样本数 | 50 |
| 准确率 | 0.8200 |
| macro-F1（已出现类别） | 0.9027 |

## 3. 分类别指标

| 类别 | 支持 | 精确率 | 召回率 | F1 | TP | FP | FN |
|---|---|---|---|---|---|---|---|
| IGNORE | 30 | 0.9565 | 0.7333 | 0.8302 | 22 | 1 | 8 |
| NOTIFY | 17 | 0.6667 | 0.9412 | 0.7805 | 16 | 8 | 1 |
| DRAFT | 2 | 1.0000 | 1.0000 | 1.0000 | 2 | 0 | 0 |
| ESCALATE | 1 | 1.0000 | 1.0000 | 1.0000 | 1 | 0 | 0 |

## 4. 混淆矩阵

| 期望 / 实际 | IGNORE | NOTIFY | DRAFT | ESCALATE |
|---|---|---|---|---|
| IGNORE | 22 | 8 | 0 | 0 |
| NOTIFY | 1 | 16 | 0 | 0 |
| DRAFT | 0 | 0 | 2 | 0 |
| ESCALATE | 0 | 0 | 0 | 1 |

## 5. 风险等级

准确率：0.9000

| 等级 | 支持 | 精确率 | 召回率 | F1 |
|---|---|---|---|---|

## 6. 错分类样本（9 条）

| message_id | 主题 | 期望 | 实际 | 标注依据 |
|---|---|---|---|---|
| qq:1613480492:227 | mung.yu 、 eunwo.o_c 和 kana_momonogi 有帖子 | IGNORE | NOTIFY | 社交动态推送 |
| qq:1613480492:239 | seoulasuna 、 kana_momonogi 和 sound_of_co | IGNORE | NOTIFY | 社交动态推送 |
| qq:1613480492:290 | Thanks for joining Mathpix! | IGNORE | NOTIFY | 产品欢迎信 |
| qq:1613480492:344 | Epic Games账户密码已更改 | NOTIFY | IGNORE | 账号状态变更告知（密码已更改） |
| qq:1613480492:417 | Important update to your Microsoft Rewar | IGNORE | NOTIFY | 积分项目推广 |
| qq:1613480492:477 | GLM Coding Plan 团队版：开发提效，管理无忧 | IGNORE | NOTIFY | 产品套餐推广 |
| qq:1613480492:510 | 让短语翻译更自然 | IGNORE | NOTIFY | 产品功能推广 |
| qq:1613480492:615 | 有 4 种新图像风格等你尝试 | IGNORE | NOTIFY | 产品功能推广 |
| qq:1613480492:616 | 你的照片，经 ChatGPT 编辑 | IGNORE | NOTIFY | 产品功能推广 |

> 留出集 70 封全部为真实邮件，仅含 IGNORE / NOTIFY。DRAFT / ESCALATE 零样本，故本报告的 macro-F1 只覆盖实际出现的类别。

