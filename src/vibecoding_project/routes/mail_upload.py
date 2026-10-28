"""서버 함수 /api/mail_upload: 로그인한 일반 사용자가 .eml을 올리면 접수·추출·검증·질문 초안까지 하고 확인 화면 값을 돌려준다(조각 11 서버 쪽).

요청·응답 모양은 docs/features/api-flow.md. 판단은 src/vibecoding_project/entrypoints/에 있고 여기는 연결만 한다.
"""
import os
from http.server import BaseHTTPRequestHandler

from vibecoding_project.entrypoints.composition import upload_dependencies
from vibecoding_project.entrypoints.http import serve_request
from vibecoding_project.entrypoints.upload import upload


def _handle(request):
    return upload(request, upload_dependencies(request.setting))


def serve(handler: BaseHTTPRequestHandler) -> None:
    serve_request(handler, _handle, os.environ.get)
