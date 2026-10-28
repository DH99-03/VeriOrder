"""서버 함수 /api/health: 배포 뒤 Python 함수가 도는지 확인하는 용도."""
import json
from http.server import BaseHTTPRequestHandler

GET_ONLY = True


def serve(handler: BaseHTTPRequestHandler) -> None:
    body = json.dumps({"status": "ok"}).encode()
    handler.send_response(200)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)
