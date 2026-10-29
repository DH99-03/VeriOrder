from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Attachment:
    filename: str
    content_type: str
    data: bytes


@dataclass(frozen=True)
class ParsedMail:
    message_id: str
    sender_address: str
    subject: str
    body_text: str
    in_reply_to: str | None
    attachments: tuple[Attachment, ...]
    mail_date: datetime | None = None
    is_bulk: bool = False  # 대량·자동 발송 머리글(구독 취소, 대량 발송, 스팸 표시)이 있는 메일
    sender_name: str = ""  # From의 표시 이름(없으면 빈 글자)
