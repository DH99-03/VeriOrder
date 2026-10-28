"""Vercel 서버 함수: 하루 한 번 크론이 불러 시세·환율을 받아 저장한다(조각 16, vercel.json의 crons).

Vercel은 환경변수 CRON_SECRET이 있으면 크론 호출에 `Authorization: Bearer <CRON_SECRET>`을 붙인다.
비밀이 없거나 맞지 않으면 아무것도 받지 않는다.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.adapters.market_job import is_authorized, run_collection  # noqa: E402
from vibecoding_project.adapters.supabase_rest import SupabaseError  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not is_authorized(self.headers.get("Authorization"), os.environ.get("CRON_SECRET")):
            return self._reply(401, {"error": "권한이 없습니다"})
        try:
            result = run_collection(os.environ.get)
        except (RuntimeError, SupabaseError):
            return self._reply(500, {"error": "수집하지 못했습니다"})  # 원인 문구는 로그에도 남기지 않는다(키·주소 방지)
        self._reply(200, result)

    def _reply(self, status, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        return
