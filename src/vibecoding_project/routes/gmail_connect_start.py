"""서버 함수 /api/gmail_connect_start: 로그인한 일반 사용자의 Gmail 연결을 시작한다(조각 19, S-11). 구글 동의 화면 주소를 JSON으로 돌려준다.

요청·응답 모양은 docs/features/gmail-connect.md. 판단은 src/vibecoding_project/entrypoints/gmail_connect.py에 있다.
"""
import os
from http.server import BaseHTTPRequestHandler

from vibecoding_project.entrypoints.gmail_connect import start
from vibecoding_project.entrypoints.gmail_connect_wiring import gmail_connect_dependencies
from vibecoding_project.entrypoints.http import serve_request


def _handle(request):
    return start(request, gmail_connect_dependencies(request.setting))


def serve(handler: BaseHTTPRequestHandler) -> None:
    serve_request(handler, _handle, os.environ.get)
