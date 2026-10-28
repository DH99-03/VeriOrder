"""Vercel 서버 함수: 로그인한 일반·경영 사용자가 거래처·상품 하나의 단가 카드를 읽는다(조각 18, S-09의 서버 쪽).

GET /api/price_card?customer_id=<uuid>&product_id=<uuid>. 쿼리를 읽어야 해서 공용 serve_request 대신 같은 모양의 처리기를 둔다.
판단은 src/vibecoding_project/entrypoints/price_card.py에 있다.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.entrypoints.http import HttpRequest, dispatch  # noqa: E402
from vibecoding_project.entrypoints.price_card import price_card  # noqa: E402
from vibecoding_project.entrypoints.price_card_wiring import price_card_dependencies  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def _serve(self):
        query = dict(parse_qsl(urlsplit(self.path).query))
        headers = {name.lower(): value for name, value in self.headers.items()}
        request = HttpRequest(self.command, headers, b"", os.environ.get)
        response = dispatch(lambda r: price_card(r, query, price_card_dependencies(r.setting)), request)
        data = json.dumps(response.body, ensure_ascii=False).encode("utf-8")
        self.send_response(response.status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")  # 역할마다 다른 값이 캐시에 남지 않게
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_DELETE = _serve

    def log_message(self, format, *args):
        return
