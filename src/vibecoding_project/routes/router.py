import importlib
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qsl, urlsplit

from vibecoding_project.entrypoints.http import write_json

# Vercel Hobby는 한 배포에 서버 함수를 12개까지만 받는다(exceeded_serverless_functions_per_deployment).
# 화면이 합쳐져 14개 안팎이 되어 배포가 막혔다. 그래서 /api/<이름>을 함수 하나(api/index.py)가 받아 이 이름표대로 넘긴다.
# collect_market만 크론이 직접 부르는 별도 함수로 둔다. 새 기능을 더해도 함수 수는 늘지 않는다.
ROUTES = frozenset({
    "agreement_save", "chat", "gmail_connect_callback", "gmail_connect_start", "gmail_poll",
    "health", "mail_upload", "outbound_decide", "outbound_save", "price_card", "request_decide", "request_register",
})


def route_name(path: str) -> str:
    """vercel.json이 /api/<이름>을 /api/index로 다시 쓰면서 이름을 fn 쿼리로 넘긴다. 쿼리가 없으면 경로의 마지막 조각을 쓴다."""
    parts = urlsplit(path)
    return dict(parse_qsl(parts.query)).get("fn") or parts.path.rstrip("/").rsplit("/", 1)[-1]


def route(handler: BaseHTTPRequestHandler) -> None:
    name = route_name(handler.path)
    if name not in ROUTES:  # 이름표에 있는 것만 불러온다(경로 조작 방지, 입력을 되돌려 보여 주지 않는다)
        return write_json(handler, 404, {"error": "없는 주소입니다. 원인: 이 서버에 그 이름의 기능이 없습니다. 해결: 주소를 확인해 주세요."})
    module = importlib.import_module(f"vibecoding_project.routes.{name}")  # 필요한 기능만 불러와 시작이 느려지지 않게 한다
    if getattr(module, "GET_ONLY", False) and handler.command != "GET":
        return write_json(handler, 405, {"error": "허용하지 않는 방식입니다. 해결: GET으로 요청해 주세요."})
    module.serve(handler)
