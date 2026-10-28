"""Vercel 서버 함수: 호출될 때마다 Gmail 받은편지함의 새 메일을 접수한다(조각 19, F14a).

5분마다의 호출은 Supabase(pg_cron + pg_net)가, 화면의 "새 메일 받기"는 서버가 같은 주소를 부른다.
Authorization: Bearer <CRON_SECRET>이 맞지 않으면 아무것도 읽지 않는다.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.adapters.gmail_poll_all import run_poll_all  # noqa: E402
from vibecoding_project.adapters.market_job import is_authorized  # noqa: E402
from vibecoding_project.adapters.supabase_rest import SupabaseError  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not is_authorized(self.headers.get("Authorization"), os.environ.get("CRON_SECRET")):
            return self._reply(401, {"error": "권한이 없습니다"})
        try:
            result = run_poll_all(os.environ.get)
        except (RuntimeError, SupabaseError):
            return self._reply(500, {"error": "접수하지 못했습니다"})  # 원인 문구는 로그에도 남기지 않는다(키·주소 방지)
        self._reply(502 if result.status == "failed" else 200, result.as_dict())

    def _reply(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        return
