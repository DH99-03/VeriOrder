import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

# (상태 코드, JSON 본문 또는 None). 연결 자체가 안 되면 OSError가 그대로 올라간다.
HttpGet = Callable[[str, Mapping[str, str]], tuple[int, Any]]

USER_AGENT = "vibecoding-project/0.1"  # 파이썬 기본값은 metalcharts 앞단이 403으로 막는다


def get_json(url: str, headers: Mapping[str, str] | None = None, timeout: float = 20) -> tuple[int, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status, raw = response.status, response.read()
    except urllib.error.HTTPError as error:
        # 오류 본문의 모양은 서비스마다 달라(미확인) 상태 코드만 쓴다
        return error.code, None
    try:
        return status, json.loads(raw)
    except json.JSONDecodeError:
        return status, None
