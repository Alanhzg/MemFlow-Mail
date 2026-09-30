"""识别邮件中需要人工审核的敏感内容。"""

from __future__ import annotations

import re


_DIRECT_TRANSFER = re.compile(
    r"(?:请(?:将|把|向|尽快|立即|转账)|需要|务必).{0,20}转账"
)
_ACCOUNT_CHANGE = re.compile(
    r"(?:账号|账户)(?:变更|更改|修改|更新|更换)"
    r"|(?:收款|银行|新|更换|修改|更新).{0,6}(?:账号|账户)"
)
_ACCOUNT_REQUEST = re.compile(
    r"(?:请|需要|尽快|立即|务必).{0,12}(?:账号|账户)"
)
_ENGLISH_SENSITIVE = re.compile(
    r"\b(?:password|credentials|bank account|account number|wire transfer|transfer funds)\b"
)
_ENGLISH_FINANCIAL = re.compile(r"\b(?:payment|invoice|contract)\b")
_ENGLISH_REQUEST = re.compile(
    r"\b(?:please|need to|must|pay|send|transfer|change|update|confirm)\b"
)
_ACCOUNT_CONTEXT_ONLY = re.compile(
    r"(?:社交|官方|游戏|音乐|平台)账号|账号安全|账号中心|账号登录"
    r"|(?:使用以下代码验证|验证码验证).{0,6}(?:账号|账户)"
)
_TRANSFER_WARNING = re.compile(r"警惕|谨防|防范|防止|避免|不要|请勿|切勿|勿转账|诈骗")


def has_high_risk_content(subject: str, body: str) -> bool:
    """保留明确敏感事项，跳过单纯的社交账号、示例词和安全提醒。"""

    normalized_subject = subject.lower()
    for fragment in re.split(r"[。！？!?；;\n]+", f"{subject}\n{body}".lower()):
        text = fragment.strip()
        if not text:
            continue
        if "付款" in text or "合同" in text:
            return True
        if "转账" in text and (
            not _TRANSFER_WARNING.search(text) or _DIRECT_TRANSFER.search(text)
        ):
            return True
        account_text = _ACCOUNT_CONTEXT_ONLY.sub("", text)
        if _ACCOUNT_CHANGE.search(account_text) or _ACCOUNT_REQUEST.search(account_text):
            return True
        if _ENGLISH_SENSITIVE.search(text):
            return True
        if _ENGLISH_FINANCIAL.search(text) and (
            _ENGLISH_FINANCIAL.search(normalized_subject)
            or _ENGLISH_REQUEST.search(text)
        ):
            return True
    return False
