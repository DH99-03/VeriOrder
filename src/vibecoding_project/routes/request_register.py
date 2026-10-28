"""서버 함수 /api/request_register: 승인된 요청을 담당자가 확정한 값으로 주문에 등록하고 완료로 만든다(조각 11 서버 쪽).

요청·응답 모양은 docs/features/api-flow.md. 판단은 src/vibecoding_project/entrypoints/에 있고 여기는 연결만 한다.
"""
import os
from http.server import BaseHTTPRequestHandler

from vibecoding_project.entrypoints.composition import register_dependencies
from vibecoding_project.entrypoints.http import serve_request
from vibecoding_project.entrypoints.register import register


def _handle(request):
    return register(request, register_dependencies(request.setting))


def serve(handler: BaseHTTPRequestHandler) -> None:
    serve_request(handler, _handle, os.environ.get)
