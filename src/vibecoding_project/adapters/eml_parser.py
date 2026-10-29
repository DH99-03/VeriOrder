from datetime import datetime
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from html.parser import HTMLParser

from vibecoding_project.domain.mail import Attachment, ParsedMail


class MailParseError(ValueError):
    """위치·원인·해결 힌트를 함께 담은 메일 읽기 오류."""


def parse_eml(raw: bytes) -> ParsedMail:
    message = BytesParser(policy=policy.default).parsebytes(raw)
    sender_name, sender = parseaddr(str(message.get("From", "")))
    if not sender:
        raise MailParseError(
            "메일 헤더 From에서 발신 주소를 읽지 못했습니다. "
            "원인: From이 없거나 주소 형식이 아닙니다. "
            "해결: 원본 .eml의 From 헤더를 확인해 주세요."
        )
    message_id = str(message.get("Message-ID", "")).strip().strip("<>")
    if not message_id:
        raise MailParseError(
            "메일 헤더 Message-ID를 읽지 못했습니다. "
            "원인: Message-ID가 없는 .eml입니다. "
            "해결: 다른 메일 프로그램에서 .eml을 다시 내려받아 확인해 주세요."
        )
    in_reply_to = str(message.get("In-Reply-To", "")).strip().strip("<>") or None
    return ParsedMail(
        message_id=message_id,
        sender_address=sender,
        subject=str(message.get("Subject", "")),
        body_text=_body_text(message),
        in_reply_to=in_reply_to,
        attachments=tuple(_attachments(message)),
        mail_date=_mail_date(message),
        is_bulk=_is_bulk(message),
        sender_name=sender_name.strip(),
    )


def _is_bulk(message: EmailMessage) -> bool:
    """구독 취소·목록 머리글, 대량 발송 표시, 자동 발송, 스팸 표시가 있으면 사람이 보낸 주문이 아니다."""
    precedence = str(message.get("Precedence", "")).strip().lower()
    auto_submitted = str(message.get("Auto-Submitted", "")).strip().lower()
    spam_flag = str(message.get("X-Spam-Flag", "")).strip().lower()
    spam_status = str(message.get("X-Spam-Status", "")).strip().lower()
    return (
        message.get("List-Unsubscribe") is not None
        or message.get("List-Id") is not None
        or precedence in {"bulk", "list", "junk"}
        or auto_submitted not in {"", "no"}
        or spam_flag.startswith("yes")
        or spam_status.startswith("yes")
    )


def _mail_date(message: EmailMessage) -> datetime | None:
    raw = message.get("Date")
    if not raw:
        return None
    try:
        return parsedate_to_datetime(str(raw))
    except (TypeError, ValueError):
        return None


def _body_text(message: EmailMessage) -> str:
    """평문이 있으면 평문을 쓴다. 평문이 없거나 비어 있으면 HTML을 글자로 바꿔 읽는다.

    HTML만 보내는 메일 프로그램이 많아서, 평문만 읽으면 본문이 빈 채로 접수된다."""
    plain = message.get_body(preferencelist=("plain",))
    text = plain.get_content() if plain is not None else ""
    if text.strip():
        return text
    html = message.get_body(preferencelist=("html",))
    return _html_to_text(html.get_content()) if html is not None else text


_SKIPPED_TAGS = {"script", "style", "head", "title"}
_LINE_BREAK_TAGS = {"br", "p", "div", "li", "ul", "ol", "table", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"}


class _TextExtractor(HTMLParser):
    """HTML에서 글자만 뽑는다. 표의 한 줄은 `칸 | 칸 | 칸`으로 한 줄에 둬서 품명·수량·단위가 같은 줄에 남게 한다."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skipped = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in _SKIPPED_TAGS:
            self._skipped += 1
        elif tag in _LINE_BREAK_TAGS:
            self.parts.append("\n")
        elif tag == "a":
            # 눈에 보이는 글자에 주소가 없어도 링크가 걸린 메일은 링크를 거르는 규칙이 알아야 한다(mailto는 제외)
            for name, value in attrs:
                if name == "href" and value and value.lower().startswith(("http://", "https://")):
                    self.parts.append(f" {value} ")

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        if tag in _LINE_BREAK_TAGS:  # <br/>는 닫는 태그가 없다
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIPPED_TAGS:
            self._skipped = max(0, self._skipped - 1)
        elif tag in ("td", "th"):
            self.parts.append(" | ")
        elif tag in _LINE_BREAK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skipped:
            self.parts.append(data)


def _html_to_text(html: str) -> str:
    extractor = _TextExtractor()
    extractor.feed(html)
    extractor.close()
    lines = (" ".join(line.split()).removesuffix(" |").removesuffix("|").strip() for line in "".join(extractor.parts).splitlines())
    return "\n".join(line for line in lines if line)


def _attachments(message: EmailMessage) -> list[Attachment]:
    return [
        Attachment(
            filename=part.get_filename() or "",
            content_type=part.get_content_type(),
            data=part.get_content(),
        )
        for part in message.iter_attachments()
    ]
