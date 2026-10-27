"""metalcharts API 시험 호출 (F19, 금속 시세).

실행: py scripts/test_metalcharts.py            # 사용량 확인(비용 0) + 시세 1회(월 한도 1 소모)
      py scripts/test_metalcharts.py --usage    # 사용량만 확인(비용 0)
      py scripts/test_metalcharts.py --raw      # 응답 전체도 출력
      py scripts/test_metalcharts.py --selftest # 키·인터넷 없이 자체 점검

키는 환경변수 METALCHARTS_API_KEY 또는 프로젝트 위쪽 폴더의 .env에서 읽는다.
키 값은 어디에도 출력하지 않는다.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

BASE_URL = "https://api.metalcharts.org/v1"
KEY_NAME = "METALCHARTS_API_KEY"
TIMEOUT_SEC = 15
SHOW_METALS = 3  # 응답 모양만 보면 되므로 앞의 몇 개만 보여 준다


def parse_env_line(line: str) -> tuple[str, str] | None:
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        return None
    name, _, value = line.partition("=")
    return name.strip(), value.strip().strip("'\"")


def find_key(start: Path) -> str | None:
    # 작업 폴더(worktree)에서 돌려도 원래 프로젝트 폴더의 .env를 찾도록 위로 올라간다
    value = os.environ.get(KEY_NAME)
    if value:
        return value
    for folder in [start, *start.parents]:
        env_file = folder / ".env"
        if not env_file.is_file():
            continue
        for line in env_file.read_text(encoding="utf-8").splitlines():
            pair = parse_env_line(line)
            if pair and pair[0] == KEY_NAME and pair[1]:
                return pair[1]
    return None


def redact(text: str, key: str) -> str:
    return text.replace(key, "***") if key else text


def call(path: str, key: str) -> tuple[int, dict[str, str], Any]:
    # User-Agent가 파이썬 기본값이면 앞단 보안 장치(Cloudflare 1010)가 403으로 막는다
    request = urllib.request.Request(
        BASE_URL + path,
        headers={"Authorization": f"Bearer {key}", "User-Agent": "vibecoding-project-test/0.1"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SEC) as response:
            status, headers, raw = response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        # 오류 본문의 형식은 문서에 없어서(미확인) 상태 코드와 헤더만 쓴다
        return error.code, dict(error.headers), None
    try:
        return status, headers, json.loads(raw)
    except json.JSONDecodeError:
        return status, headers, None


def explain_error(status: int, headers: dict[str, str]) -> str:
    if status == 401:
        return "키가 없거나 올바르지 않습니다. .env의 키를 다시 확인해 주세요."
    if status == 403:
        return "현재 플랜에서 쓸 수 없는 데이터이거나, 앞단 보안 장치가 접속을 막았습니다(User-Agent 확인)."
    if status == 429:
        wait = headers.get("Retry-After")
        return "호출 한도를 넘었습니다." + (f" {wait}초 뒤에 다시 시도해 주세요." if wait else "")
    return f"서버가 정상 응답하지 못했습니다. (상태 코드 {status})"


def show_quota(headers: dict[str, str]) -> None:
    lower = {name.lower(): value for name, value in headers.items()}
    for label, name in (("이번 달 남은 횟수", "x-ratelimit-month-remaining"),
                        ("이번 달 한도", "x-ratelimit-month-limit"),
                        ("이번 분 남은 횟수", "x-ratelimit-remaining")):
        print(f"  {label}: {lower.get(name, '헤더 없음(미확인)')}")


def show_prices(body: Any) -> None:
    data = body.get("data") if isinstance(body, dict) else None
    if not isinstance(data, dict) or not data:
        print("  data 항목이 없거나 모양이 다릅니다. --raw로 전체를 확인해 주세요.")
        return
    print(f"  금속 코드 {len(data)}개: {', '.join(data)}")
    for code in list(data)[:SHOW_METALS]:
        item = data[code]
        fields = list(item) if isinstance(item, dict) else type(item).__name__
        print(f"  {code}: 필드 {fields}")


def run(key: str, usage_only: bool, raw: bool) -> int:
    print("1) 사용량 확인 (비용 0)")
    status, headers, body = call("/usage", key)
    print(f"  상태 코드: {status}")
    if status == 200:
        print("  내용: " + redact(json.dumps(body, ensure_ascii=False), key))
        show_quota(headers)
    else:
        print("  " + explain_error(status, headers))
        # 무료 플랜은 사용량 조회가 막혀 있을 수 있어(403), 시세 조회는 계속 시도한다
        if usage_only or status != 403:
            return 1
    if usage_only:
        return 0

    print("2) 시세 조회 (월 한도 1 소모)")
    status, headers, body = call("/prices", key)
    print(f"  상태 코드: {status}")
    if status != 200:
        print("  " + explain_error(status, headers))
        return 1
    show_prices(body)
    show_quota(headers)
    if raw:
        print(redact(json.dumps(body, ensure_ascii=False, indent=2), key))
    return 0


def selftest() -> None:
    assert parse_env_line("METALCHARTS_API_KEY='abc'") == (KEY_NAME, "abc")
    assert parse_env_line("# 주석") is None and parse_env_line("") is None
    assert redact("Bearer secret123", "secret123") == "Bearer ***"
    assert "한도" in explain_error(429, {}) and "5초" in explain_error(429, {"Retry-After": "5"})
    assert "키" in explain_error(401, {})
    print("자체 점검 통과 (네트워크 호출 없음)")


def main() -> int:
    args = set(sys.argv[1:])
    if "--selftest" in args:
        selftest()
        return 0
    key = find_key(Path(__file__).resolve().parent)
    if not key:
        print(f"{KEY_NAME}를 찾지 못했습니다. 프로젝트 폴더의 .env에 직접 넣어 주세요.")
        return 2
    return run(key, usage_only="--usage" in args, raw="--raw" in args)


if __name__ == "__main__":
    sys.exit(main())
