"""gmail_fetch.py의 자체 점검. 구글 호출과 인터넷 없이 파서와 새 메일 처리를 확인한다.

실행: py -X utf8 scripts/gmail_fetch.py --selftest
"""
from __future__ import annotations

import base64
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gmail_fetch import collect_added_ids, decode_b64url, html_to_text, parse_message  # noqa: E402
from test_gmail import inside_repo  # noqa: E402


def b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("=")


def selftest() -> None:
    assert decode_b64url(b64("안녕")) == "안녕".encode("utf-8")  # 패딩이 없어도 읽힌다
    assert html_to_text("<head><title>x</title></head><p>안녕 <b>주문</b></p><script>1</script>") == "안녕 주문"
    plain = {"mimeType": "text/plain", "body": {"data": b64("안녕 주문")}}
    html = {"mimeType": "text/html", "body": {"data": b64("<p>안녕 <b>주문</b></p>")}}
    csv = {"mimeType": "text/csv", "filename": "a.csv", "body": {"attachmentId": "att1", "size": 10}}
    both = {"id": "m1", "payload": {"mimeType": "multipart/mixed", "headers": [{"name": "Subject", "value": "시험"}],
            "parts": [{"mimeType": "multipart/alternative", "parts": [plain, html]}, csv]}}
    parsed = parse_message(both)
    assert parsed["body_text"] == "안녕 주문" and parsed["subject"] == "시험"
    assert parsed["attachments"][0]["filename"] == "a.csv" and parsed["attachments"][0]["attachment_id"] == "att1"
    only_html = parse_message({"id": "m2", "payload": {"mimeType": "text/html", "body": {"data": html["body"]["data"]}}})
    assert only_html["body_text"] == "안녕 주문" and only_html["has_html"] and not only_html["attachments"]
    euc = {"mimeType": "text/plain", "headers": [{"name": "Content-Type", "value": 'text/plain; charset="euc-kr"'}],
           "body": {"data": base64.urlsafe_b64encode("주문".encode("euc-kr")).decode("ascii")}}
    assert parse_message({"id": "m3", "payload": euc})["body_text"] == "주문"
    pages = [{"history": [{"messagesAdded": [{"message": {"id": "a", "labelIds": ["INBOX"]}},
                                              {"message": {"id": "x", "labelIds": ["SENT"]}}]}], "nextPageToken": "t"},
             {"history": [{"messagesAdded": [{"message": {"id": "a", "labelIds": ["INBOX"]}},
                                              {"message": {"id": "b", "labelIds": ["INBOX"]}}]}]}]
    assert collect_added_ids(_FakeService(pages), "1") == ["a", "b"]  # 보낸 메일 제외, 중복 제거, 쪽 넘김
    assert inside_repo(Path(__file__)) and not inside_repo(Path(Path.home().anchor) / "no_repo_here.json")
    print("자체 점검 통과 (구글 호출 없음)")


class _Request:
    def __init__(self, value: Any) -> None:
        self.value = value

    def execute(self) -> Any:
        return self.value


class _FakeService:
    def __init__(self, pages: list[dict[str, Any]]) -> None:
        self.pages = list(pages)

    def users(self) -> "_FakeService":
        return self

    def history(self) -> "_FakeService":
        return self

    def list(self, **_: Any) -> _Request:
        return _Request(self.pages.pop(0))
