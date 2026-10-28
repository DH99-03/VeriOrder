"""서버 함수 /api/price_card: 로그인한 일반·경영 사용자가 거래처·상품 하나의 단가 카드를 읽는다(조각 18, S-09의 서버 쪽).

GET /api/price_card?customer_id=<uuid>&product_id=<uuid>. 쿼리를 읽어야 해서 공용 serve_request 대신 같은 모양의 처리를 둔다.
판단은 src/vibecoding_project/entrypoints/price_card.py에 있다.
"""
import json
import os
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qsl, urlsplit

from vibecoding_project.entrypoints.http import HttpRequest, dispatch
from vibecoding_project.entrypoints.price_card import price_card
from vibecoding_project.entrypoints.price_card_wiring import price_card_dependencies


def serve(handler: BaseHTTPRequestHandler) -> None:
    query = dict(parse_qsl(urlsplit(handler.path).query))
    headers = {name.lower(): value for name, value in handler.headers.items()}
    request = HttpRequest(handler.command, headers, b"", os.environ.get)
    response = dispatch(lambda r: price_card(r, query, price_card_dependencies(r.setting)), request)
    data = json.dumps(response.body, ensure_ascii=False).encode("utf-8")
    handler.send_response(response.status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-store")  # 역할마다 다른 값이 캐시에 남지 않게
    handler.end_headers()
    handler.wfile.write(data)
