"""Vercel 서버 함수: 로그인한 일반 사용자의 Gmail 연결을 시작한다(조각 19, S-11). 구글 동의 화면 주소를 JSON으로 돌려준다.

요청·응답 모양은 docs/features/gmail-connect.md. 판단은 src/vibecoding_project/entrypoints/gmail_connect.py에 있다.
"""
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.entrypoints.gmail_connect import start  # noqa: E402
from vibecoding_project.entrypoints.gmail_connect_wiring import gmail_connect_dependencies  # noqa: E402
from vibecoding_project.entrypoints.http import serve_request  # noqa: E402


def _handle(request):
    return start(request, gmail_connect_dependencies(request.setting))


class handler(BaseHTTPRequestHandler):
    """Vercel은 `class handler(BaseHTTPRequestHandler)`를 소스에서 직접 찾는다. 대입(`handler = ...`)으로는 함수가 만들어지지 않는다."""

    def _serve(self) -> None:
        serve_request(self, _handle, os.environ.get)

    do_GET = do_POST = do_PUT = do_DELETE = _serve

    def log_message(self, format, *args):
        return
