"""Vercel 서버 함수: 로그인한 일반 사용자의 Gmail 연결을 시작한다(조각 19, S-11). 구글 동의 화면 주소를 JSON으로 돌려준다.

요청·응답 모양은 docs/features/gmail-connect.md. 판단은 src/vibecoding_project/entrypoints/gmail_connect.py에 있다.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.entrypoints.gmail_connect import start  # noqa: E402
from vibecoding_project.entrypoints.gmail_connect_wiring import gmail_connect_dependencies  # noqa: E402
from vibecoding_project.entrypoints.http import make_handler  # noqa: E402

handler = make_handler(lambda request: start(request, gmail_connect_dependencies(request.setting)), os.environ.get)
