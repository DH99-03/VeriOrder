"""Vercel 서버 함수 하나로 모든 /api/<이름>을 받는다(길잡이).

Hobby 플랜은 한 배포에 서버 함수 12개까지라서, 기능마다 파일을 두지 않고 vercel.json이 /api/<이름>을 이 함수로 다시 쓴다.
이름별 처리는 src/vibecoding_project/routes/<이름>.py이고, 크론이 직접 부르는 collect_market만 별도 파일이다.
"""
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.routes.router import route  # noqa: E402


class handler(BaseHTTPRequestHandler):
    """Vercel은 `class handler(BaseHTTPRequestHandler)`를 소스에서 직접 찾는다. 대입(`handler = ...`)으로는 함수가 만들어지지 않는다."""

    def _serve(self) -> None:
        route(self)

    do_GET = do_POST = do_PUT = do_DELETE = _serve

    def log_message(self, format, *args):
        return
