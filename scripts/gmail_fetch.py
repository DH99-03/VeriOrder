"""Gmail 본문·첨부 읽기와 새 메일 감지 시험 (F14a).

실행(프로젝트 폴더에서):
  uv run --no-project --with google-api-python-client --with google-auth-oauthlib scripts/gmail_fetch.py [옵션]

옵션:
  --latest [N]      최근 N통(기본 1)의 본문 미리보기와 첨부 확인
  --once            새 메일을 한 번 확인(처음 실행은 '지금부터'를 기준으로 저장만 함)
  --watch SEC       SEC초마다 새 메일 확인. --checks N으로 횟수를 제한(0이면 Ctrl+C까지)
  --save-eml DIR    읽은 메일을 .eml 원문으로 저장(DIR은 저장소 밖)
  --reset           새 메일 감지 기준을 지움
  --selftest        구글 호출 없이 자체 점검

설정과 보안은 test_gmail.py와 같다. 키·토큰은 출력하지 않는다.
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
import time
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_gmail import explain_http_error, inside_repo, load_credentials, mask_email, resolve_files  # noqa: E402

PREVIEW_CHARS = 160
STATE_NAME = "gmail_state.json"
SEEN_LIMIT = 200
CALLS = [0]  # 디버깅용: 이번 실행의 구글 호출 횟수


def call(request: Any) -> Any:
    CALLS[0] += 1
    return request.execute()


def decode_b64url(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "head"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self.SKIP:
            self._skip += 1
        elif tag in ("br", "p", "div", "tr", "li"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    text = re.sub(r"[ \t]+", " ", "".join(parser.parts))
    return re.sub(r"\n\s*\n+", "\n", text).strip()


def walk_parts(part: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield part
    for child in part.get("parts", []):
        yield from walk_parts(child)


def part_text(part: dict[str, Any]) -> str:
    # 본문 조각마다 글자 인코딩이 다를 수 있어 헤더의 charset을 따른다
    charset = "utf-8"
    for header in part.get("headers", []):
        found = re.search(r'charset="?([\w-]+)', header["value"], re.I) if header["name"].lower() == "content-type" else None
        if found:
            charset = found.group(1)
    raw = decode_b64url(part["body"]["data"])
    try:
        return raw.decode(charset, "replace")
    except LookupError:
        return raw.decode("utf-8", "replace")


def parse_message(message: dict[str, Any]) -> dict[str, Any]:
    payload = message.get("payload", {})
    headers = {h["name"].lower(): h["value"] for h in payload.get("headers", [])}
    plain, html, attachments = "", "", []
    for part in walk_parts(payload):
        body, mime = part.get("body", {}), part.get("mimeType", "")
        if part.get("filename"):
            attachments.append({"filename": part["filename"], "mime": mime, "size": body.get("size", 0),
                                "attachment_id": body.get("attachmentId"), "data": body.get("data")})
        elif mime == "text/plain" and body.get("data") and not plain:
            plain = part_text(part)
        elif mime == "text/html" and body.get("data") and not html:
            html = part_text(part)
    text = plain.strip() or html_to_text(html)
    return {"id": message.get("id"), "from": headers.get("from", "?"), "subject": headers.get("subject", "(제목 없음)"),
            "date": headers.get("date", "?"), "body_text": text, "has_html": bool(html), "attachments": attachments}


def check_attachment(service: Any, message_id: str, att: dict[str, Any]) -> str:
    """첨부를 실제로 내려받아 선언된 크기와 맞는지 확인한다(내용은 저장하지 않는다)."""
    if att["data"]:
        data = decode_b64url(att["data"])
    elif att["attachment_id"]:
        got = call(service.users().messages().attachments().get(userId="me", messageId=message_id, id=att["attachment_id"]))
        data = decode_b64url(got["data"])
    else:
        return "내려받을 방법이 없음(미확인)"
    verdict = "크기 일치" if len(data) == att["size"] else f"크기 불일치(선언 {att['size']})"
    first = ""
    if att["mime"].startswith("text/"):
        first = " | 첫 줄: " + data.decode("utf-8-sig", "replace").splitlines()[0][:60]
    return f"{len(data)}바이트 내려받음, {verdict}{first}"


def show_message(service: Any, message: dict[str, Any]) -> None:
    info = parse_message(message)
    preview = re.sub(r"\s+", " ", info["body_text"])[:PREVIEW_CHARS] or "(본문 없음)"
    print(f"  - {info['date']} | {info['from']} | {info['subject']}")
    print(f"      본문({'HTML 있음' if info['has_html'] else '텍스트'}): {preview}")
    if not info["attachments"]:
        print("      첨부: 없음")
    for att in info["attachments"]:
        print(f"      첨부: {att['filename']} ({att['mime']}) → {check_attachment(service, info['id'], att)}")


def save_eml(service: Any, message_id: str, folder: Path) -> Path:
    raw = call(service.users().messages().get(userId="me", id=message_id, format="raw"))
    stamp = datetime.fromtimestamp(int(raw["internalDate"]) / 1000).strftime("%Y%m%d-%H%M%S")
    target = folder / f"{stamp}_{message_id}.eml"
    target.write_bytes(decode_b64url(raw["raw"]))
    return target


def load_state(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def collect_added_ids(service: Any, start_history_id: str) -> list[str]:
    ids: list[str] = []
    token = None
    while True:
        page = call(service.users().history().list(userId="me", startHistoryId=start_history_id,
                                                   historyTypes=["messageAdded"], labelId="INBOX", pageToken=token))
        for record in page.get("history", []):
            for added in record.get("messagesAdded", []):
                if "INBOX" in added["message"].get("labelIds", []) and added["message"]["id"] not in ids:
                    ids.append(added["message"]["id"])
        token = page.get("nextPageToken")
        if not token:
            return ids


def poll_new(service: Any, state_path: Path) -> tuple[str, list[str]]:
    """('기준 저장' | '새 메일' | '다시 맞춤', 새 메일 id 목록)을 돌려준다."""
    from googleapiclient.errors import HttpError

    state = load_state(state_path)
    current = call(service.users().getProfile(userId="me"))["historyId"]
    if not state.get("history_id"):
        state_path.write_text(json.dumps({"history_id": current, "seen": []}), encoding="utf-8")
        return "기준 저장", []
    try:
        found = collect_added_ids(service, state["history_id"])
    except HttpError as error:
        if error.resp.status != 404:
            raise
        # 기준이 너무 오래되면 구글이 기록을 지운다. 그 사이의 메일은 놓쳤으므로 알려 준다
        state_path.write_text(json.dumps({"history_id": current, "seen": state.get("seen", [])}), encoding="utf-8")
        return "다시 맞춤", []
    seen = state.get("seen", [])
    fresh = [mail_id for mail_id in found if mail_id not in seen]
    state_path.write_text(json.dumps({"history_id": current, "seen": (seen + fresh)[-SEEN_LIMIT:]}), encoding="utf-8")
    return "새 메일", fresh


def report_poll(service: Any, state_path: Path, eml_dir: Path | None) -> None:
    stamp = datetime.now().strftime("%H:%M:%S")
    kind, ids = poll_new(service, state_path)
    if kind == "기준 저장":
        print(f"[{stamp}] 지금부터 도착하는 메일을 감지합니다. (기준을 저장했습니다)")
    elif kind == "다시 맞춤":
        print(f"[{stamp}] 못 읽은 구간이 있습니다. 기준이 오래되어 다시 맞췄습니다.")
    elif not ids:
        print(f"[{stamp}] 자료가 없습니다. (새 메일 없음)")  # 0건이 아니라 '내용 없음'
    else:
        print(f"[{stamp}] 새 메일 {len(ids)}통:")
        for mail_id in ids:
            show_message(service, call(service.users().messages().get(userId="me", id=mail_id, format="full")))
            if eml_dir:
                print(f"      .eml 저장: {save_eml(service, mail_id, eml_dir).name}")


def show_latest(service: Any, count: int, eml_dir: Path | None) -> None:
    listing = call(service.users().messages().list(userId="me", labelIds=["INBOX"], maxResults=count))
    messages = listing.get("messages", [])
    print(f"받은 시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    if not messages:
        print("자료가 없습니다. (받은편지함에 메일이 없음)")
    for item in messages:
        show_message(service, call(service.users().messages().get(userId="me", id=item["id"], format="full")))
        if eml_dir:
            print(f"      .eml 저장: {save_eml(service, item['id'], eml_dir).name}")


def run(args: argparse.Namespace, secret_file: Path, token_file: Path) -> int:
    try:
        from googleapiclient.discovery import build
        from googleapiclient.errors import HttpError
        from google.auth.exceptions import RefreshError
    except ImportError:
        print("구글 라이브러리가 없습니다. 파일 맨 위의 uv run 명령으로 실행해 주세요.")
        return 2
    state_path = token_file.with_name(STATE_NAME)
    if args.reset:
        state_path.unlink(missing_ok=True)
        print("새 메일 감지 기준을 지웠습니다.")
    eml_dir = Path(args.save_eml) if args.save_eml else None
    if eml_dir:
        eml_dir.mkdir(parents=True, exist_ok=True)
    try:
        service = build("gmail", "v1", credentials=load_credentials(secret_file, token_file))
        print("로그인한 계정: " + mask_email(call(service.users().getProfile(userId="me")).get("emailAddress", "")))
        if args.once or args.watch:
            watch(service, state_path, eml_dir, args)
        elif not args.reset or args.latest is not None:
            show_latest(service, args.latest or 1, eml_dir)
    except RefreshError:
        print("못 읽었습니다. 토큰이 만료됐습니다. 토큰 파일을 지우고 다시 로그인해 주세요.")
        return 1
    except HttpError as error:
        print("못 읽었습니다. " + explain_http_error(error.resp.status))
        return 1
    except KeyboardInterrupt:
        print("중단했습니다.")
    finally:
        print(f"(이번 실행의 구글 호출: {CALLS[0]}회)")
    return 0


def watch(service: Any, state_path: Path, eml_dir: Path | None, args: argparse.Namespace) -> None:
    done = 0
    while True:
        try:
            report_poll(service, state_path, eml_dir)
        except Exception as error:  # noqa: BLE001 - 한 번 실패해도 계속 지켜본다. 기준은 그대로라 놓친 메일은 다음에 읽는다
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 못 읽었습니다. 다음에 다시 시도합니다. ({type(error).__name__})")
        done += 1
        if not args.watch or (args.checks and done >= args.checks):
            return
        time.sleep(args.watch)


def main() -> int:
    parser = argparse.ArgumentParser(description="Gmail 본문·첨부 읽기와 새 메일 감지 시험")
    parser.add_argument("--latest", type=int, nargs="?", const=1)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--watch", type=int, metavar="SEC")
    parser.add_argument("--checks", type=int, default=0)
    parser.add_argument("--save-eml", metavar="DIR")
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        from selftest_gmail_fetch import selftest  # 자체 점검은 파일 크기 때문에 따로 둔다

        selftest()
        return 0
    if args.save_eml and inside_repo(Path(args.save_eml)):
        print("저장 폴더가 저장소 안에 있습니다. 메일 원문은 저장소 밖에 저장해 주세요.")
        return 2
    files = resolve_files(Path(__file__).resolve().parent)
    return run(args, *files) if files else 2


if __name__ == "__main__":
    sys.exit(main())
