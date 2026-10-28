"""서버 함수 /api/agreement_save: 로그인한 일반 사용자가 근거 메일을 보고 확인한 합의 사실을 저장한다(조각 23 서버 쪽).

요청·응답 모양은 docs/features/api-flow.md. 판단은 src/vibecoding_project/entrypoints/에 있고 여기는 연결만 한다.
"""
import os
from http.server import BaseHTTPRequestHandler

from vibecoding_project.entrypoints.agreement import save_agreement
from vibecoding_project.entrypoints.composition import agreement_dependencies
from vibecoding_project.entrypoints.http import serve_request


def _handle(request):
    return save_agreement(request, agreement_dependencies(request.setting))


def serve(handler: BaseHTTPRequestHandler) -> None:
    serve_request(handler, _handle, os.environ.get)
