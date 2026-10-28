"""Vercel 서버 함수: 구글 동의 화면이 사용자를 돌려보내는 곳(조각 19, S-11). 열쇠를 저장하고 연결 화면으로 되돌려 보낸다.

JSON이 아니라 화면 이동(302)으로 답하므로 공용 serve_request(JSON 응답)를 쓰지 않는다.
"""
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.entrypoints.gmail_connect import CONNECT_SCREEN, finish  # noqa: E402
from vibecoding_project.entrypoints.gmail_connect_wiring import gmail_connect_dependencies  # noqa: E402
from vibecoding_project.entrypoints.http import HttpError  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        query = dict(parse_qsl(urlsplit(self.path).query))
        try:
            target = finish(query, gmail_connect_dependencies(os.environ.get))
        except HttpError:  # 서버 설정이 빠진 경우. 화면이 안내를 고르도록 같은 모양으로 돌려보낸다
            target = f"{CONNECT_SCREEN}?gmail=failed"
        self.send_response(302)
        self.send_header("Location", target)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def log_message(self, format, *args):
        return
