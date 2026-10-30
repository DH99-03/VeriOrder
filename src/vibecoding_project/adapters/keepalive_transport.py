import http.client
import json
import urllib.parse
from collections.abc import Mapping
from typing import Any

_STALE = (http.client.HTTPException, ConnectionError, TimeoutError, OSError)


class KeepAliveTransport:
    """같은 서버로 가는 요청이 연결(TLS 악수)을 다시 쓰게 한다. 단가 카드는 한 요청에서 Supabase를 여러 번 읽어 매번 새로 연결하면 느리다.

    읽기(GET)만 다시 시도한다. 쓰기는 서버가 받았는지 알 수 없어 중복될 수 있으므로 오류를 그대로 올린다.
    스레드마다 따로 쓰지 않는다(한 요청 안에서만 쓴다)."""

    def __init__(self, timeout: float = 20) -> None:
        self._timeout = timeout
        self._connections: dict[str, http.client.HTTPConnection] = {}

    def __call__(self, method: str, url: str, headers: Mapping[str, str], body: bytes | None) -> tuple[int, Any]:
        parts = urllib.parse.urlsplit(url)
        path = parts.path + (f"?{parts.query}" if parts.query else "")
        attempts = 2 if method == "GET" else 1
        for attempt in range(attempts):
            connection = self._connection(parts)
            try:
                connection.request(method, path, body=body, headers=dict(headers))
                response = connection.getresponse()
                raw = response.read()
                break
            except _STALE:
                self._drop(parts)
                if attempt + 1 == attempts:
                    raise
        try:
            return response.status, json.loads(raw) if raw else None
        except json.JSONDecodeError:
            return response.status, None

    def close(self) -> None:
        for connection in self._connections.values():
            connection.close()
        self._connections.clear()

    def _connection(self, parts: urllib.parse.SplitResult) -> http.client.HTTPConnection:
        key = f"{parts.scheme}://{parts.netloc}"
        if key not in self._connections:
            factory = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
            self._connections[key] = factory(parts.netloc, timeout=self._timeout)
        return self._connections[key]

    def _drop(self, parts: urllib.parse.SplitResult) -> None:
        connection = self._connections.pop(f"{parts.scheme}://{parts.netloc}", None)
        if connection is not None:
            connection.close()
