"""Vercel 서버 함수: 로그인한 일반 사용자가 근거 메일을 보고 확인한 합의 사실을 저장한다(조각 23 서버 쪽).

요청·응답 모양은 docs/features/api-flow.md. 판단은 src/vibecoding_project/entrypoints/에 있고 여기는 연결만 한다.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.entrypoints.agreement import save_agreement  # noqa: E402
from vibecoding_project.entrypoints.composition import agreement_dependencies  # noqa: E402
from vibecoding_project.entrypoints.http import make_handler  # noqa: E402

handler = make_handler(lambda request: save_agreement(request, agreement_dependencies(request.setting)), os.environ.get)
