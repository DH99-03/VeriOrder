import json
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import quote, urlencode

from vibecoding_project.adapters.supabase_rest import SupabaseError, SupabaseRest, Transport

# (방식, 주소, 머리글, 본문) → (상태 코드, 본문 바이트). 원문 .eml은 JSON이 아니라 바이트로 오간다.
StorageTransport = Callable[[str, str, Mapping[str, str], bytes | None], tuple[int, bytes]]


def _send_bytes(method: str, url: str, headers: Mapping[str, str], body: bytes | None) -> tuple[int, bytes]:
    request = urllib.request.Request(url, data=body, method=method, headers=dict(headers))
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


class SupabaseRw(SupabaseRest):
    """SupabaseRest에 줄 쓰기(insert, patch, delete)를 더한다. 바뀐 줄을 돌려받아 '조건이 맞아 바뀌었는지' 알 수 있다."""

    def __init__(self, url: str, api_key: str, *, user_jwt: str | None = None, transport: Transport | None = None,
                 storage_transport: StorageTransport = _send_bytes) -> None:
        super().__init__(url, api_key, user_jwt=user_jwt, **({"transport": transport} if transport else {}))
        self._storage_base, self._send_bytes = url.rstrip("/") + "/storage/v1/object", storage_transport

    def insert(self, table: str, row: Mapping[str, Any] | list[Mapping[str, Any]]) -> list[dict]:
        return self._write("POST", f"{self._base}/{table}", row)

    def patch(self, table: str, row: Mapping[str, Any], **filters: str) -> list[dict]:
        """filters(예: id='eq.1', status='eq.pending')에 맞는 줄만 바꾼다. 맞는 줄이 없으면 빈 목록."""
        return self._write("PATCH", f"{self._base}/{table}?{_query(filters)}", row)

    def delete(self, table: str, **filters: str) -> list[dict]:
        return self._write("DELETE", f"{self._base}/{table}?{_query(filters)}", None)

    def storage_upload(self, bucket: str, path: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        """같은 경로에 다시 올리면 덮어쓴다(x-upsert)."""
        headers = {**self._headers, "Content-Type": content_type, "x-upsert": "true"}
        self._storage("POST", bucket, path, headers, data)

    def storage_download(self, bucket: str, path: str) -> bytes:
        return self._storage("GET", bucket, path, {k: v for k, v in self._headers.items() if k != "Content-Type"}, None)

    def _storage(self, method: str, bucket: str, path: str, headers: Mapping[str, str], data: bytes | None) -> bytes:
        status, body = self._send_bytes(method, f"{self._storage_base}/{bucket}/{quote(path, safe='/')}", headers, data)
        if status >= 400:
            try:
                info = json.loads(body)
            except ValueError:
                info = {}
            raise SupabaseError(status, str(info.get("statusCode", "")), str(info.get("message", "저장소 요청이 거부되었습니다")))
        return body

    def _write(self, method: str, url: str, row: Mapping[str, Any] | list[Mapping[str, Any]] | None) -> list[dict]:
        body = None if row is None else json.dumps(row, ensure_ascii=False).encode("utf-8")
        status, data = self._send(method, url, {**self._headers, "Prefer": "return=representation"}, body)
        if status >= 400:
            info = data if isinstance(data, dict) else {}
            raise SupabaseError(status, str(info.get("code", "")), str(info.get("message", "DB 요청이 거부되었습니다")))
        return data if isinstance(data, list) else []


def _query(filters: Mapping[str, str]) -> str:
    if not filters:
        raise ValueError("조건 없이 patch/delete를 부르면 표 전체가 바뀝니다. 조건(예: id='eq.…')을 넣어 주세요.")
    return urlencode(filters)
