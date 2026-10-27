from dataclasses import dataclass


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
