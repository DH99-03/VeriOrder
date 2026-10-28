"""서버 함수(api/index.py)를 로컬 8000번 포트에서 띄운다. Vercel이 /api/<이름>을 api/index.py로 보내는 것(vercel.json의 rewrites)을 흉내 낸다.

`npm run dev`는 Python 함수를 실행하지 않아 로컬에서는 /api/chat 같은 주소가 404다. 이 서버를 띄우고 화면 서버를 아래처럼 연결하면
챗봇 답까지 로컬에서 확인할 수 있다(web/features/chat/actions.ts의 CHAT_API_ORIGIN).

실행: py scripts/dev_api.py                        # 터미널 하나
      $env:CHAT_API_ORIGIN="http://localhost:8000"; npm run dev   # 다른 터미널(PowerShell). bash는 CHAT_API_ORIGIN=... npm run dev
      포트를 바꾸려면 DEV_API_PORT를 정한다.

주의: .env의 값으로 운영과 같은 DB와 모델 키를 쓴다. 질문은 가상 자료만 하고, 모델 호출 비용이 조금 든다.
요청마다 경로와 상태 코드만 출력하고 키·토큰·요청 내용은 출력하지 않는다.
"""
import os
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(ROOT / "src"))

for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    key, _, value = line.partition("=")
    os.environ.setdefault(key.strip(), value.strip().strip("\"'").strip())  # 값이 따옴표로 감싸여 있어도 읽는다(Next.js와 같다)

from index import handler  # noqa: E402


class LoggingHandler(handler):
    def log_message(self, format, *args):
        print(f"{self.command} {self.path.split('?')[0]} -> {args[1] if len(args) > 1 else '?'}", flush=True)


if __name__ == "__main__":
    port = int(os.environ.get("DEV_API_PORT", "8000"))
    print(f"로컬 서버 함수: http://localhost:{port} (끄려면 Ctrl+C)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), LoggingHandler).serve_forever()
