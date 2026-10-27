from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parseaddr

from vibecoding_project.domain.mail import Attachment, ParsedMail


class MailParseError(ValueError):
    """위치·원인·해결 힌트를 함께 담은 메일 읽기 오류."""


def parse_eml(raw: bytes) -> ParsedMail:
    message = BytesParser(policy=policy.default).parsebytes(raw)
    sender = parseaddr(str(message.get("From", "")))[1]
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
    )


def _body_text(message: EmailMessage) -> str:
    part = message.get_body(preferencelist=("plain",))
    return part.get_content() if part is not None else ""


def _attachments(message: EmailMessage) -> list[Attachment]:
    return [
        Attachment(
            filename=part.get_filename() or "",
            content_type=part.get_content_type(),
            data=part.get_content(),
        )
        for part in message.iter_attachments()
    ]
