"""서버 함수 /api/gmail_poll: 호출될 때마다 Gmail 받은편지함의 새 메일을 접수한다(조각 19, F14a).

5분마다의 호출은 Supabase(pg_cron + pg_net)가, 화면의 "새 메일 받기"는 서버가 같은 주소를 부른다.
Authorization: Bearer <CRON_SECRET>이 맞지 않으면 아무것도 읽지 않는다.
"""
import json
import os
from http.server import BaseHTTPRequestHandler

from vibecoding_project.adapters.gmail_poll_all import run_poll_all
from vibecoding_project.adapters.market_job import is_authorized
from vibecoding_project.adapters.supabase_rest import SupabaseError

GET_ONLY = True


def serve(handler: BaseHTTPRequestHandler) -> None:
    if not is_authorized(handler.headers.get("Authorization"), os.environ.get("CRON_SECRET")):
        return _reply(handler, 401, {"error": "권한이 없습니다"})
    try:
        result = run_poll_all(os.environ.get)
    except (RuntimeError, SupabaseError):
        return _reply(handler, 500, {"error": "접수하지 못했습니다"})  # 원인 문구는 로그에도 남기지 않는다(키·주소 방지)
    _reply(handler, 502 if result.status == "failed" else 200, result.as_dict())


def _reply(handler: BaseHTTPRequestHandler, status: int, body: dict) -> None:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)
