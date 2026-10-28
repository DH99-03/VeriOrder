"""Vercel 서버 함수: 승인된 요청을 담당자가 확정한 값으로 주문에 등록하고 완료로 만든다(조각 11 서버 쪽).

요청·응답 모양은 docs/features/api-flow.md. 판단은 src/vibecoding_project/entrypoints/에 있고 여기는 연결만 한다.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.entrypoints.composition import register_dependencies  # noqa: E402
from vibecoding_project.entrypoints.register import register  # noqa: E402
from vibecoding_project.entrypoints.http import make_handler  # noqa: E402

handler = make_handler(lambda request: register(request, register_dependencies(request.setting)), os.environ.get)
