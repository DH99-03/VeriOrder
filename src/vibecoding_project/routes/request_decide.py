"""서버 함수 /api/request_decide: 로그인한 일반 사용자가 요청을 승인하거나 반려한다(조각 11 서버 쪽).

요청·응답 모양은 docs/features/api-flow.md. 판단은 src/vibecoding_project/entrypoints/에 있고 여기는 연결만 한다.
"""
import os
from http.server import BaseHTTPRequestHandler

from vibecoding_project.entrypoints.composition import decide_dependencies
from vibecoding_project.entrypoints.decide import decide
from vibecoding_project.entrypoints.http import serve_request


def _handle(request):
    return decide(request, decide_dependencies(request.setting))


def serve(handler: BaseHTTPRequestHandler) -> None:
    serve_request(handler, _handle, os.environ.get)
