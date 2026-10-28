"""Vercel 서버 함수: 로그인한 일반 사용자가 .eml을 올리면 접수·추출·검증·질문 초안까지 하고 확인 화면 값을 돌려준다(조각 11 서버 쪽).

요청·응답 모양은 docs/features/api-flow.md. 판단은 src/vibecoding_project/entrypoints/에 있고 여기는 연결만 한다.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.entrypoints.composition import upload_dependencies  # noqa: E402
from vibecoding_project.entrypoints.http import make_handler  # noqa: E402
from vibecoding_project.entrypoints.upload import upload  # noqa: E402

handler = make_handler(lambda request: upload(request, upload_dependencies(request.setting)), os.environ.get)
