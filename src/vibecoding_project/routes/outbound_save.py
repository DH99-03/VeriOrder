"""서버 함수 /api/outbound_save: 챗봇이 보여 준 초안을 담당자가 저장하면 보낼 메일함에 '보내기 전'으로 올린다(발송하지 않는다).

요청·응답 모양은 docs/features/outbox-flow.md. 판단은 src/vibecoding_project/entrypoints/outbound.py에 있고 여기는 연결만 한다.
"""
import os
from http.server import BaseHTTPRequestHandler

from vibecoding_project.entrypoints.composition import outbound_dependencies
from vibecoding_project.entrypoints.http import serve_request
from vibecoding_project.entrypoints.outbound import save_outbound


def _handle(request):
    return save_outbound(request, outbound_dependencies(request.setting))


def serve(handler: BaseHTTPRequestHandler) -> None:
    serve_request(handler, _handle, os.environ.get)
