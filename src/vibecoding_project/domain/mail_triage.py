import re
from collections.abc import Iterable

from vibecoding_project.domain.catalog import Customer
from vibecoding_project.domain.mail import ParsedMail
from vibecoding_project.domain.matching import normalize_key

AD_OR_AUTOMATED = "광고·자동 발송"
HAS_LINK = "링크 포함"
PERSONAL_INFO = "개인정보·계정 보안"

# 한국 광고 메일은 제목 앞에 (광고)를 붙여야 한다. 자동 발송 주소는 사람이 쓴 주문이 아니다
_AD_SUBJECT = re.compile(r"^\s*[\(\[]?\s*광고\s*[\)\]]")
_AUTOMATED_SENDERS = {"noreply", "no-reply", "donotreply", "do-not-reply", "mailer-daemon", "postmaster"}
_LINK = re.compile(r"(?i)(?:https?://|www\.)\S+")
_LINK_TAIL = ".,;:!?)]}>\"'。、」』"  # 문장 끝 기호가 주소에 붙어 잡힌다
_AUTHORITY = re.compile(r"(?i)^(?:https?://)?([^/\\?#]*)")
# 2단계 도메인을 쓰는 나라 코드(co.kr, or.kr, com.au 등)의 가운데 글자. 공개 접미사 목록 없이 회사 도메인을 가늠하는 데 쓴다
_SECOND_LEVEL = {"co", "or", "ne", "go", "ac", "pe", "re", "com", "net", "org", "edu", "gov"}
# 누구나 주소를 만들 수 있는 서비스라 "보낸 사람 자신의 사이트"라는 말이 성립하지 않는다
_SHARED_MAIL_SITES = {
    "gmail.com", "googlemail.com", "naver.com", "daum.net", "hanmail.net", "kakao.com", "nate.com",
    "outlook.com", "hotmail.com", "live.com", "yahoo.com", "icloud.com", "proton.me", "protonmail.com",
}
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
            "해결: 주문 메일이 맞다면 링크와 개인정보를 뺀 뒤 다시 보내 달라고 거래처에 알려 주세요. "
            "링크가 거래처 자신의 홈페이지뿐이라면, 그 거래처의 발신 주소를 회사 설정에 등록하면 접수됩니다."
        )


def trusted_senders(customers: Iterable[Customer]) -> frozenset[str]:
    """믿을 수 있는 보낸 사람. 등록된 거래처의 발신 주소다(기존 거래처 식별과 같은 정확히 일치 기준)."""
    return frozenset(normalize_key(address) for customer in customers for address in customer.sender_addresses)


def reject_reasons(mail: ParsedMail, trusted: frozenset[str] = frozenset()) -> tuple[str, ...]:
    """제외해야 하는 이유(없으면 빈 튜플). 같은 메일이면 같은 결과다.

    trusted는 등록된 거래처 발신 주소다. 그 보낸 사람의 메일에서만 자기 회사 사이트 링크를 허용한다."""
    text = f"{mail.subject}\n{mail.body_text}"
    reasons = []
    if _is_ad_or_automated(mail):
        reasons.append(AD_OR_AUTOMATED)
    if _has_untrusted_link(text, mail.sender_address, trusted):
        reasons.append(HAS_LINK)
    if _has_personal_info(text):
        reasons.append(PERSONAL_INFO)
    return tuple(reasons)


def _is_ad_or_automated(mail: ParsedMail) -> bool:
    local_part = mail.sender_address.split("@", 1)[0].lower()
    return mail.is_bulk or bool(_AD_SUBJECT.search(mail.subject)) or local_part in _AUTOMATED_SENDERS


def _has_untrusted_link(text: str, sender: str, trusted: frozenset[str]) -> bool:
    """링크가 하나라도 있고 모두 '등록 거래처가 보낸 자기 회사 사이트'가 아니면 True.

    모르는 보낸 사람은 자기 도메인 링크도 막는다. 피싱은 가짜 도메인으로 보내고 같은 도메인으로 링크를 걸기 때문이다."""
    own_site = _own_site(sender) if normalize_key(sender) in trusted else None
    return any(own_site is None or _site_root(_link_host(match.group())) != own_site for match in _LINK.finditer(text))


def _own_site(sender: str) -> str | None:
    domain = sender.rsplit("@", 1)[1].lower() if "@" in sender else ""
    root = _site_root(domain)
    return None if not domain or root in _SHARED_MAIL_SITES else root


def _link_host(url: str) -> str:
    """주소의 호스트. 사용자 정보(`회사.com@가짜.test`의 앞부분)와 포트를 떼므로 속임수 주소는 가짜.test가 호스트로 나온다.

    브라우저는 역슬래시도 슬래시로 읽으므로 `가짜.test\\@회사.com`의 호스트도 가짜.test다."""
    authority = _AUTHORITY.match(url.rstrip(_LINK_TAIL))
    host = authority.group(1).rsplit("@", 1)[-1] if authority else ""
    if host.startswith("["):  # IPv6 주소는 회사 사이트가 아니다
        return ""
    return host.split(":", 1)[0].rstrip(".").lower()


def _site_root(host: str) -> str:
    labels = host.lower().rstrip(".").split(".")
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in _SECOND_LEVEL:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:]) if len(labels) >= 2 else ""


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
