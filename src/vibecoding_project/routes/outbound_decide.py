"""서버 함수 /api/outbound_decide: 보낼 메일함에서 "보내기"(마지막으로 다듬은 글 반영) 또는 "보내지 않기"(사유 필수)를 정한다.

실제 메일 발송은 하지 않고 상태만 바꾼다(발송 도구는 아직 없다). 판단은 src/vibecoding_project/entrypoints/outbound.py에 있다.
"""
import os
from http.server import BaseHTTPRequestHandler

from vibecoding_project.entrypoints.composition import outbound_dependencies
from vibecoding_project.entrypoints.http import serve_request
from vibecoding_project.entrypoints.outbound import decide_outbound


def _handle(request):
    return decide_outbound(request, outbound_dependencies(request.setting))


def serve(handler: BaseHTTPRequestHandler) -> None:
    serve_request(handler, _handle, os.environ.get)
