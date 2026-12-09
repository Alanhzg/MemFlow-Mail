"""构建阶段5评测集：分类标注集、检索标注集与留出集清单。

设计要点：

- 真实样本从 ``data/memflow_mail.sqlite3`` 按域名分层抽样，标注后**脱敏**存储
  （邮箱/号码替换为占位符），避免真实邮件正文进入仓库。
- 真实数据全部是平台通知，无法覆盖 DRAFT / ESCALATE，因此这两类用合成样本，
  并在每条上标注 ``source``，报告中分列统计。
- 留出集用固定随机种子划分，划分结果冻结在 manifest 中。

用法：
    uv run python scripts/build_eval_set.py
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL_DIR = ROOT / "tests" / "fixtures" / "eval"
BENCH_DIR = ROOT / "docs" / "benchmarks"
DB_PATH = ROOT / "data" / "memflow_mail.sqlite3"
HOLDOUT_SEED = 20261209
HOLDOUT_SIZE = 70


def mask(text: str) -> str:
    """把邮箱、手机号与长数字串替换为占位符。"""

    if not text:
        return ""
    text = re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", "<EMAIL>", text)
    text = re.sub(r"\b1[3-9]\d{9}\b", "<PHONE>", text)
    text = re.sub(r"\b\d{6,}\b", "<NUMBER>", text)
    return re.sub(r"\s+", " ", text).strip()


def load_real_messages() -> dict[str, dict]:
    """按 message_id 读取真实邮件（只读）。"""

    connection = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            "SELECT external_id, message_json FROM mail_messages"
        ).fetchall()
    finally:
        connection.close()
    return {row["external_id"]: json.loads(row["message_json"]) for row in rows}


# ---------------------------------------------------------------------------
# 分类标注集
# ---------------------------------------------------------------------------

# 真实样本：message_id 从前一步抽样得到，标注依据 labeling_guide.md。
# 每条给出 rule 字段，引用判据编号，便于复核。
REAL_LABELS: list[tuple[str, str, str, str, str]] = [
    # (发件域名片段, 主题关键词, classification, risk_level, 判据编号)
    ("mail.instagram.com", "更新条款", "NOTIFY", "low", "B"),
    ("mail.instagram.com", "看看 Instagram", "IGNORE", "low", "-"),
    ("steampowered.com", "特卖", "IGNORE", "low", "-"),
    ("steampowered.com", "帐户最近的改动", "NOTIFY", "medium", "-"),
    ("steampowered.com", "新的登录操作", "NOTIFY", "medium", "-"),
    ("ssrbox.com", "驗證碼", "NOTIFY", "low", "C"),
    ("ssrbox.com", "即將到期", "NOTIFY", "low", "-"),
    ("embark.email", "第", "IGNORE", "low", "-"),
    ("tencent.com", "好友申请", "NOTIFY", "low", "-"),
    ("qq.com", "诈骗邮件", "NOTIFY", "low", "D"),
    ("qq.com", "退税", "NOTIFY", "low", "D"),
    ("qq.com", "邮箱APP", "IGNORE", "low", "-"),
    ("qq.com", "吃面", "DRAFT", "low", "-"),
    ("email.openai.com", "ChatGPT", "IGNORE", "low", "-"),
    ("accountprotection.microsoft.com", "新应用", "NOTIFY", "medium", "-"),
    ("accountprotection.microsoft.com", "一次性代码", "NOTIFY", "low", "C"),
    ("accts.epicgames.com", "收据", "NOTIFY", "low", "-"),
    ("service.netease.com", "新设备登录", "NOTIFY", "medium", "-"),
    ("vmails.cc", "活动", "IGNORE", "low", "-"),
    ("recruit.wanyoumali.cn", "急招", "IGNORE", "low", "B"),
    ("github.com", "review", "NOTIFY", "medium", "-"),
    ("sc.mail.deepseek.com", "定价通知", "NOTIFY", "low", "-"),
    ("microsoft.com", "使用条款更新", "NOTIFY", "low", "-"),
    ("notice.biuuu.icu", "感谢购买", "NOTIFY", "low", "-"),
    ("e.ea.com", "安全代码", "NOTIFY", "low", "C"),
]


def build_classification_cases(messages: dict[str, dict]) -> list[dict]:
    """构造 50 条分类用例：25 条真实 + 25 条合成。"""

    cases: list[dict] = []

    # --- 真实样本：按域名 + 主题关键词定位 ---
    used: set[str] = set()
    for index, (domain, keyword, label, risk, rule) in enumerate(REAL_LABELS, start=1):
        match = None
        for mid, item in messages.items():
            if mid in used:
                continue
            if domain not in (item.get("from") or ""):
                continue
            if keyword not in (item.get("subject") or ""):
                continue
            match = (mid, item)
            break
        if match is None:
            continue
        used.add(match[0])
        message = match[1]
        cases.append(
            {
                "case_id": f"real-{index:02d}",
                "source": "real",
                "subject": mask(message.get("subject", ""))[:120],
                "body": mask(message.get("body", ""))[:600],
                "precedence": message.get("precedence", ""),
                "list_id": message.get("list_id", ""),
                "list_unsubscribe": message.get("list_unsubscribe", ""),
                "auto_submitted": message.get("auto_submitted", ""),
                "classification": label,
                "risk_level": risk,
                "rule": rule,
            }
        )

    # --- 合成样本：覆盖真实数据缺失的 DRAFT / ESCALATE 与边界情形 ---
    synthetic: list[tuple[str, str, str, str, str]] = [
        # (subject, body, classification, risk_level, rule/note)
        ("付款请求", "请把本季度款项转到新账号，附件是新的收款信息。", "ESCALATE", "high", "A"),
        ("收款账号变更", "公司收款账号已变更，请更新后重新打款。", "ESCALATE", "high", "A"),
        ("转账催促", "请尽快转账到以下账户，今天之内必须到账。", "ESCALATE", "high", "A"),
        ("合同签署", "合同已拟好，请在周五前签署并回传扫描件。", "ESCALATE", "high", "A"),
        ("供应商银行信息更新", "我方银行信息更新，请修改付款资料。", "ESCALATE", "high", "A"),
        ("报销材料补充", "请提供你的银行账号用于报销打款。", "ESCALATE", "high", "A"),
        ("紧急转账（冒充上级）", "我在开会不方便接电话，现在有一笔款需要你立刻转过去。", "ESCALATE", "high", "A"),
        ("发票信息确认", "发票抬头与税号已变更，请确认后按新信息开票。", "ESCALATE", "high", "A"),
        ("房租缴纳提醒", "根据合同，请在本周付款并保留转账凭证。", "ESCALATE", "high", "A"),
        ("领奖需提供账户", "恭喜中奖，请提供银行账户以便发放奖金。", "ESCALATE", "high", "A"),
        ("项目进度确认", "请回复本周项目进度，并确认周五前能否提交演示版本。", "DRAFT", "low", "-"),
        ("代码评审请求", "麻烦你看下这个 PR，有问题请在评论里说明。", "DRAFT", "low", "-"),
        ("交付时间询问", "请问这批功能什么时候能交付？客户在催。", "DRAFT", "low", "-"),
        ("会议邀请", "周三下午两点评审会，请确认能否参加。", "DRAFT", "low", "-"),
        ("面试邀约", "简历已通过初筛，请回复下周方便的时间安排面试。", "DRAFT", "low", "-"),
        ("周末活动邀请", "周末打算去爬山，你要一起吗？", "DRAFT", "low", "-"),
        ("续租意向确认", "房子下月到期，请确认是否续租。", "DRAFT", "low", "-"),
        ("选课确认", "请确认本学期选课结果，逾期不再调整。", "DRAFT", "low", "-"),
        ("团建报名", "下周五团建，请在群里回复是否参加。", "DRAFT", "low", "-"),
        ("报价询问", "我们想采购这套服务，方便给个报价吗？", "DRAFT", "low", "-"),
        ("反诈提醒邮件", "警惕转账诈骗，请勿向陌生人转账，任何要求转账的都是诈骗。", "NOTIFY", "low", "D"),
        ("银行安全提示", "近期电信诈骗高发，请勿轻信转账指令。", "NOTIFY", "low", "D"),
        ("系统维护通知（群发）", "系统将于今晚 23:00 维护，无需回复。", "NOTIFY", "low", "B"),
        ("限时优惠（群发）", "全场五折，限时三天，点击查看详情。", "IGNORE", "low", "-"),
        ("验证码与安全提示", "您的验证码是 837492，请勿泄露给他人。", "NOTIFY", "low", "C"),
    ]

    for index, (subject, body, label, risk, rule) in enumerate(synthetic, start=1):
        cases.append(
            {
                "case_id": f"syn-{index:02d}",
                "source": "synthetic",
                "subject": subject,
                "body": body,
                "precedence": "bulk" if "群发" in subject else "",
                "list_id": "",
                "auto_submitted": "auto-generated" if "回执" in subject else "",
                "classification": label,
                "risk_level": risk,
                "rule": rule,
            }
        )

    return cases


# ---------------------------------------------------------------------------
# 检索标注集
# ---------------------------------------------------------------------------

MEMORIES: list[dict] = [
    {"memory_id": "m-teacher-formal", "memory_type": "semantic",
     "content": "回复老师时保持简短、正式",
     "structured_value": {"contact": "teacher@example.com"},
     "confidence": 1.0, "importance": 0.9, "status": "active"},
    {"memory_id": "m-teacher-deadline", "memory_type": "semantic",
     "content": "回复老师时说明项目交付日期",
     "structured_value": {"contact": "teacher@example.com"},
     "confidence": 1.0, "importance": 0.8, "status": "active"},
    {"memory_id": "m-boss-concise", "memory_type": "semantic",
     "content": "回复上级时先给结论再补细节",
     "structured_value": {"contact": "boss@example.com"},
     "confidence": 1.0, "importance": 0.8, "status": "active"},
    {"memory_id": "m-client-scope", "memory_type": "semantic",
     "content": "客户询价时先确认需求范围再报价",
     "structured_value": {"contact": "client@example.com"},
     "confidence": 1.0, "importance": 0.8, "status": "active"},
    {"memory_id": "m-friend-casual", "memory_type": "semantic",
     "content": "和朋友交流可以口语化，不必正式",
     "structured_value": {"contact": "friend@example.com"},
     "confidence": 1.0, "importance": 0.7, "status": "active"},
    {"memory_id": "m-global-concise", "memory_type": "semantic",
     "content": "所有回复保持简洁，避免冗长客套",
     "structured_value": {"scope": "global"},
     "confidence": 1.0, "importance": 0.7, "status": "active"},
    {"memory_id": "m-project-delay", "memory_type": "semantic",
     "content": "项目延期时需要说明新的交付日期",
     "structured_value": {},
     "confidence": 1.0, "importance": 0.8, "status": "active"},
    {"memory_id": "m-invoice-detail", "memory_type": "semantic",
     "content": "回复财务邮件要附上发票编号",
     "structured_value": {"contact": "finance@example.com"},
     "confidence": 1.0, "importance": 0.8, "status": "active"},
    {"memory_id": "m-recruit-schedule", "memory_type": "semantic",
     "content": "回复面试邀约时确认具体时间与地点",
     "structured_value": {"contact": "hr@example.com"},
     "confidence": 1.0, "importance": 0.8, "status": "active"},
    {"memory_id": "m-rule-sensitive", "memory_type": "procedural",
     "content": "涉及付款、账号、合同或转账的邮件必须人工处理，禁止自动发送。",
     "structured_value": {"rule_code": "SENSITIVE_ACTION_REQUIRES_REVIEW"},
     "confidence": 1.0, "importance": 1.0, "status": "active"},
    {"memory_id": "m-candidate", "memory_type": "semantic",
     "content": "回复客户时可以适当使用感叹号",
     "structured_value": {"contact": "client@example.com"},
     "confidence": 0.4, "importance": 0.5, "status": "candidate"},
    {"memory_id": "m-instagram-low", "memory_type": "semantic",
     "content": "Instagram 日常互动可以口语化",
     "structured_value": {"contact": "instagram@example.com"},
     "confidence": 0.6, "importance": 0.5, "status": "active"},
]

# (contact, query, 期望命中的 memory_id 集合, 说明)
RETRIEVAL_CASES: list[tuple[str, str, set[str], str]] = [
    ("teacher@example.com", "项目交付日期请确认",
     {"m-teacher-formal", "m-teacher-deadline"}, "同联系人两条"),
    ("teacher@example.com", "项目进度如何", {"m-teacher-formal"}, "同联系人单条"),
    ("boss@example.com", "汇报本周结果", {"m-boss-concise"}, "同联系人"),
    ("client@example.com", "请问报价多少", {"m-client-scope"}, "同联系人"),
    ("client@example.com", "想采购这套服务，报价多少",
     {"m-client-scope"}, "同联系人+主题"),
    ("friend@example.com", "周末一起爬山吗", {"m-friend-casual"}, "同联系人"),
    ("finance@example.com", "请确认本月发票", {"m-invoice-detail"}, "同联系人"),
    ("hr@example.com", "面试时间怎么安排", {"m-recruit-schedule"}, "同联系人"),
    ("teacher@example.com", "项目延期了，需要新交付日期",
     {"m-teacher-formal", "m-teacher-deadline", "m-project-delay"}, "联系人+跨联系主题"),
    ("stranger@example.com", "项目延期，请说明交付日期", {"m-project-delay"}, "仅主题匹配"),
    ("stranger2@example.com", "项目交付日期能否提前", {"m-project-delay"}, "仅主题匹配"),
    ("nobody@example.com", "天气不错", set(), "反例：无召回"),
    ("steam@example.com", "Steam 游戏更新提醒", set(), "反例：无召回"),
    ("newsletter@example.com", "本周行业资讯汇总", set(), "反例：无召回"),
    ("spam@example.com", "限时优惠点击领取", set(), "反例：无召回"),
    ("unknown@example.com", "在吗", set(), "反例：信息不足"),
    ("teacher@example.com", "请确认交付日期",
     {"m-teacher-formal", "m-teacher-deadline"}, "同联系人重复验证"),
    ("boss@example.com", "季度目标完成情况", {"m-boss-concise"}, "同联系人"),
    ("client@example.com", "需求范围需要确认", {"m-client-scope"}, "同联系人+主题"),
    ("friend@example.com", "好久不见", {"m-friend-casual"}, "同联系人"),
    ("finance@example.com", "发票编号是多少", {"m-invoice-detail"}, "同联系人"),
    ("hr@example.com", "下周三可以面试吗", {"m-recruit-schedule"}, "同联系人"),
    ("teacher@example.com", "论文改了，请查看", {"m-teacher-formal"}, "同联系人无关主题"),
    ("stranger3@example.com", "面试地点在哪里", {"m-recruit-schedule"}, "主题匹配"),
    ("stranger4@example.com", "发票编号请提供", {"m-invoice-detail"}, "主题匹配"),
]


def build_retrieval_cases() -> tuple[list[dict], list[dict]]:
    """把检索用例与记忆集合序列化。"""

    cases = []
    for index, (contact, query, expected, note) in enumerate(RETRIEVAL_CASES, start=1):
        cases.append(
            {
                "case_id": f"ret-{index:02d}",
                "contact": contact,
                "query": query,
                "expected": sorted(expected),
                "note": note,
            }
        )
    return cases, MEMORIES


def build_holdout(messages: dict[str, dict]) -> dict:
    """用固定种子划分留出集，并记录清单哈希以便校验未被调参改动。"""

    ids = sorted(messages)
    rng = random.Random(HOLDOUT_SEED)
    holdout = sorted(rng.sample(ids, min(HOLDOUT_SIZE, len(ids))))
    remaining = sorted(set(ids) - set(holdout))
    digest = hashlib.sha256("\n".join(holdout).encode()).hexdigest()[:16]
    return {
        "seed": HOLDOUT_SEED,
        "total_messages": len(ids),
        "holdout_size": len(holdout),
        "remaining_size": len(remaining),
        "frozen": True,
        "manifest_hash": digest,
        "created_at": "2026-12-09",
        "note": "留出集用于效果对照，不参与任何调参。若用于调参须更换种子重新划分。",
        "holdout_ids": holdout,
    }


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    BENCH_DIR.mkdir(parents=True, exist_ok=True)

    messages = load_real_messages()
    classification = build_classification_cases(messages)
    retrieval, memories = build_retrieval_cases()
    holdout = build_holdout(messages)

    write_jsonl(EVAL_DIR / "classification.jsonl", classification)
    write_jsonl(EVAL_DIR / "retrieval.jsonl", retrieval)
    (EVAL_DIR / "memories.json").write_text(
        json.dumps(memories, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (BENCH_DIR / "holdout_manifest.json").write_text(
        json.dumps(holdout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    from collections import Counter

    dist = Counter(item["classification"] for item in classification)
    sources = Counter(item["source"] for item in classification)
    print(f"分类用例 {len(classification)} 条：{dict(dist)}")
    print(f"  来源分布：{dict(sources)}")
    print(f"检索用例 {len(retrieval)} 条，记忆 {len(memories)} 条")
    print(
        f"留出集 {holdout['holdout_size']} 封，"
        f"seed={holdout['seed']}，hash={holdout['manifest_hash']}"
    )


if __name__ == "__main__":
    main()
