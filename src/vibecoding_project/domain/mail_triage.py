import re

from vibecoding_project.domain.mail import ParsedMail

AD_OR_AUTOMATED = "광고·자동 발송"
HAS_LINK = "링크 포함"
PERSONAL_INFO = "개인정보·계정 보안"

# 한국 광고 메일은 제목 앞에 (광고)를 붙여야 한다. 자동 발송 주소는 사람이 쓴 주문이 아니다
_AD_SUBJECT = re.compile(r"^\s*[\(\[]?\s*광고\s*[\)\]]")
_AUTOMATED_SENDERS = {"noreply", "no-reply", "donotreply", "do-not-reply", "mailer-daemon", "postmaster"}
_LINK = re.compile(r"(?i)(?:https?://|www\.)\S+")
# 주민등록번호 모양. 2020년 10월 이후 번호는 검증 숫자가 없어 모양만 본다(주문번호와 우연히 겹칠 수 있다)
_RESIDENT_NUMBER = re.compile(r"(?<!\d)\d{6}[- ]?[1-4]\d{6}(?!\d)")
_CARD_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
# 비밀번호·인증 번호를 알리는 메일은 사람이 보낸 주문이 아니고, 그 내용 자체가 비밀이다
_SECURITY_WORDS = re.compile(
    r"(?i)비밀번호|인증\s*번호|인증\s*코드|보안\s*코드|일회용|2단계\s*인증|보안\s*알림|로그인\s*알림"
    r"|\botp\b|verification code|security code|one-time|password"
)


class MailRejected(Exception):
    """주문 처리 대상이 아닌 메일. 저장하거나 외부 모델에 보내지 않는다. 메일 내용은 오류에 넣지 않는다."""

    def __init__(self, reasons: tuple[str, ...]) -> None:
        self.reasons = reasons
        super().__init__(
            f"이 메일은 접수하지 않았습니다. 원인: {', '.join(reasons)} 메일은 주문 처리 대상에서 제외합니다. "
            "해결: 주문 메일이 맞다면 링크와 개인정보를 뺀 뒤 다시 보내 달라고 거래처에 알려 주세요."
        )


def reject_reasons(mail: ParsedMail) -> tuple[str, ...]:
    """제외해야 하는 이유(없으면 빈 튜플). 같은 메일이면 같은 결과다."""
    text = f"{mail.subject}\n{mail.body_text}"
    reasons = []
    if _is_ad_or_automated(mail):
        reasons.append(AD_OR_AUTOMATED)
    if _LINK.search(text):
        reasons.append(HAS_LINK)
    if _has_personal_info(text):
        reasons.append(PERSONAL_INFO)
    return tuple(reasons)


def _is_ad_or_automated(mail: ParsedMail) -> bool:
    local_part = mail.sender_address.split("@", 1)[0].lower()
    return mail.is_bulk or bool(_AD_SUBJECT.search(mail.subject)) or local_part in _AUTOMATED_SENDERS


def _has_personal_info(text: str) -> bool:
    return (
        bool(_RESIDENT_NUMBER.search(text))
        or any(_passes_luhn(match.group()) for match in _CARD_CANDIDATE.finditer(text))
        or bool(_SECURITY_WORDS.search(text))
    )


def _passes_luhn(candidate: str) -> bool:
    digits = [int(ch) for ch in candidate if ch.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for index, digit in enumerate(reversed(digits)):
        if index % 2:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0
