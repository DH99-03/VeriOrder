"""Gmail API 시험 호출 (F14a, 새 메일 수신).

받은편지함 최근 5통의 보낸 사람·제목·날짜만 읽는다(본문은 읽지 않는다).

실행: uv run --no-project --with google-api-python-client --with google-auth-oauthlib scripts/test_gmail.py
      py scripts/test_gmail.py --selftest   # 라이브러리·인터넷 없이 자체 점검

설정(환경변수 또는 프로젝트 위쪽 폴더의 .env):
  GMAIL_CLIENT_SECRET_FILE  구글에서 내려받은 OAuth 클라이언트 JSON 경로 (필수)
  GMAIL_TOKEN_FILE          로그인 뒤 생기는 토큰 파일 경로 (없으면 클라이언트 JSON 옆의 gmail_token.json)

두 파일은 비밀이므로 저장소 폴더 안에 있으면 실행하지 않는다. 값은 어디에도 출력하지 않는다.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
SECRET_KEY = "GMAIL_CLIENT_SECRET_FILE"
TOKEN_KEY = "GMAIL_TOKEN_FILE"
HEADERS = ["From", "Subject", "Date"]
MAX_MAILS = 5


def parse_env_line(line: str) -> tuple[str, str] | None:
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    name, _, value = line.partition("=")
    return name.strip(), value.strip().strip("'\"")


def read_setting(name: str, start: Path) -> str | None:
    # 작업 폴더(worktree)에서 돌려도 원래 프로젝트 폴더의 .env를 찾도록 위로 올라간다
    value = os.environ.get(name)
    if value:
        return value
    for folder in [start, *start.parents]:
        env_file = folder / ".env"
        if not env_file.is_file():
            continue
        for line in env_file.read_text(encoding="utf-8").splitlines():
            pair = parse_env_line(line)
            if pair and pair[0] == name and pair[1]:
                return pair[1]
    return None


def inside_repo(path: Path) -> bool:
    # .git은 폴더이거나(일반) 파일이다(worktree). 어느 쪽이든 저장소 안으로 본다
    return any((folder / ".git").exists() for folder in path.resolve().parents)


def mask_email(address: str) -> str:
    name, _, domain = address.partition("@")
    return f"{name[:1]}***@{domain}"


def loopback_port(secret_file: Path) -> int:
    # 웹 앱 유형은 등록된 리디렉션 주소의 포트를 그대로 써야 한다(다르면 redirect_uri_mismatch).
    # 데스크톱 앱 유형은 아무 포트(0)나 된다
    data = json.loads(secret_file.read_text(encoding="utf-8"))
    if "web" not in data:
        return 0
    for uri in data["web"].get("redirect_uris", []):
        parsed = urlparse(uri)
        if parsed.hostname in ("localhost", "127.0.0.1") and parsed.port:
            return parsed.port
    raise ValueError("웹 앱 클라이언트에 localhost 리디렉션 주소가 없습니다. 콘솔에서 http://localhost:8000/ 를 추가해 주세요.")


def load_credentials(secret_file: Path, token_file: Path) -> Any:
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if token_file.is_file():
        creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)
    if creds and creds.valid:
        return creds
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    else:
        print("브라우저가 열리면 시험용 계정으로 로그인하고 허용해 주세요.")
        flow = InstalledAppFlow.from_client_secrets_file(str(secret_file), SCOPES)
        creds = flow.run_local_server(port=loopback_port(secret_file))
    token_file.write_text(creds.to_json(), encoding="utf-8")
    return creds


def explain_http_error(status: int) -> str:
    if status == 401:
        return "로그인 정보가 맞지 않습니다. 토큰 파일을 지우고 다시 로그인해 주세요."
    if status == 403:
        return "권한이 없습니다. Gmail API 사용 설정과 테스트 사용자 등록, 허용한 권한을 확인해 주세요."
    if status == 429:
        return "호출 한도를 넘었습니다. 잠시 뒤에 다시 시도해 주세요."
    return f"서버가 정상 응답하지 못했습니다. (상태 코드 {status})"


def read_inbox(service: Any) -> None:
    profile = service.users().getProfile(userId="me").execute()
    print(f"로그인한 계정: {mask_email(profile.get('emailAddress', ''))}  (시험용 계정이 맞는지 확인하세요)")
    listing = service.users().messages().list(userId="me", labelIds=["INBOX"], maxResults=MAX_MAILS).execute()
    messages = listing.get("messages", [])
    print(f"받은 시각: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    if not messages:
        print("자료가 없습니다. (받은편지함에 메일이 없음)")  # 0건이 아니라 '내용 없음'으로 보인다
        return
    print(f"최근 {len(messages)}통:")
    for item in messages:
        mail = service.users().messages().get(
            userId="me", id=item["id"], format="metadata", metadataHeaders=HEADERS
        ).execute()
        head = {h["name"]: h["value"] for h in mail.get("payload", {}).get("headers", [])}
        print(f"  - {head.get('Date', '?')} | {head.get('From', '?')} | {head.get('Subject', '(제목 없음)')}")


def run(secret_file: Path, token_file: Path) -> int:
    try:
        from googleapiclient.discovery import build
        from googleapiclient.errors import HttpError
        from google.auth.exceptions import RefreshError
    except ImportError:
        print("구글 라이브러리가 없습니다. 파일 맨 위의 uv run 명령으로 실행해 주세요.")
        return 2
    try:
        service = build("gmail", "v1", credentials=load_credentials(secret_file, token_file))
        read_inbox(service)
    except RefreshError:
        # 동의 화면이 '테스트' 상태면 토큰이 7일 뒤 만료된다
        print("못 읽었습니다. 토큰이 만료됐습니다. 토큰 파일을 지우고 다시 로그인해 주세요.")
        return 1
    except HttpError as error:
        print("못 읽었습니다. " + explain_http_error(error.resp.status))
        return 1
    except (ValueError, OSError) as error:
        # 설정 문제(리디렉션 주소 없음) 또는 포트가 이미 쓰이는 경우. 키 값은 메시지에 없다
        print(f"연결을 시작하지 못했습니다. {error}")
        return 1
    return 0


def selftest() -> None:
    import tempfile

    assert parse_env_line("GMAIL_CLIENT_SECRET_FILE='C:/x/y.json'") == (SECRET_KEY, "C:/x/y.json")
    assert parse_env_line("# 주석") is None
    assert mask_email("test.user@gmail.com") == "t***@gmail.com"
    assert "토큰" in explain_http_error(401) and "429" not in explain_http_error(429)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / ".git").mkdir()
        assert inside_repo(root / "a" / "secret.json")
    with tempfile.TemporaryDirectory() as folder:
        assert not inside_repo(Path(folder) / "secret.json")
        web = Path(folder) / "web.json"
        web.write_text(json.dumps({"web": {"redirect_uris": ["http://localhost:8000/"]}}), encoding="utf-8")
        assert loopback_port(web) == 8000
        desktop = Path(folder) / "installed.json"
        desktop.write_text(json.dumps({"installed": {}}), encoding="utf-8")
        assert loopback_port(desktop) == 0
    print("자체 점검 통과 (구글 호출 없음)")


def resolve_files(here: Path) -> tuple[Path, Path] | None:
    """클라이언트 JSON과 토큰 파일 경로를 찾는다. 문제가 있으면 안내를 출력하고 None을 돌려준다."""
    secret = read_setting(SECRET_KEY, here)
    if not secret:
        print(f"{SECRET_KEY}를 찾지 못했습니다. 클라이언트 JSON의 경로를 프로젝트 폴더의 .env에 직접 넣어 주세요.")
        return None
    secret_file = Path(secret)
    token_file = Path(read_setting(TOKEN_KEY, here) or secret_file.with_name("gmail_token.json"))
    if not secret_file.is_file():
        print("클라이언트 JSON 파일이 그 경로에 없습니다. 경로를 확인해 주세요.")
        return None
    if inside_repo(secret_file) or inside_repo(token_file):
        print("비밀 파일이 저장소 폴더 안에 있습니다. 프로젝트 폴더 밖으로 옮긴 뒤 다시 실행해 주세요.")
        return None
    return secret_file, token_file


def main() -> int:
    if "--selftest" in sys.argv[1:]:
        selftest()
        return 0
    files = resolve_files(Path(__file__).resolve().parent)
    return run(*files) if files else 2


if __name__ == "__main__":
    sys.exit(main())
