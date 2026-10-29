"""scripts/smoke_check.py가 "나쁜 배포"를 실제로 실패로 잡는지 시험한다(통과하는 것만 보면 점검이 아무것도 못 잡아도 모른다)."""
import importlib.util
import threading
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

_spec = importlib.util.spec_from_file_location("smoke_check", Path(__file__).resolve().parents[1] / "scripts" / "smoke_check.py")
smoke = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(smoke)

LOGIN = next(c for c in smoke.CHECKS if c.path == "/login")
INBOX = next(c for c in smoke.CHECKS if c.path == "/inbox")
CHAT = next(c for c in smoke.CHECKS if c.path == "/api/chat")
CALLBACK = next(c for c in smoke.CHECKS if c.path == "/auth/callback")


class EvaluateTest(unittest.TestCase):
    def test_운영에_개발용_로그인이_보이면_실패(self):
        self.assertEqual(smoke.evaluate(LOGIN, 200, {}, "Google로 로그인"), [])
        self.assertTrue(smoke.evaluate(LOGIN, 200, {}, "Google로 로그인 임시용 로그인"))

    def test_구글_로그인_버튼이_없으면_실패(self):
        self.assertTrue(smoke.evaluate(LOGIN, 200, {}, "로그인이 아직 연결되지 않았어요"))

    def test_로그인_없이_업무_내용이_보이면_실패(self):
        self.assertEqual(smoke.evaluate(INBOX, 307, {"location": "/login"}, ""), [])
        self.assertTrue(smoke.evaluate(INBOX, 200, {}, "가상식당 구매팀 5월 3주차 주문 /login"))

    def test_로그인으로_보내지_않으면_실패(self):
        self.assertTrue(smoke.evaluate(INBOX, 200, {}, "접수함"))

    def test_본문에_login_글자만_있고_이동이_아니면_실패(self):
        # 로그아웃 링크나 번들 경로의 "/login"은 로그인 이동이 아니다. 실제 거래처 이름이 새는 경우도 가짜 글자 표시 없이 잡는다
        self.assertTrue(smoke.evaluate(INBOX, 200, {}, "<a href='/login'>로그아웃</a> 한우리식당 5월 주문"))
        self.assertTrue(smoke.evaluate(INBOX, 200, {}, "/login/gmail.js"))
        self.assertEqual(smoke.evaluate(INBOX, 200, {}, "...NEXT_REDIRECT;replace;/login;307;..."), [])

    def test_3xx여도_로그인이_아닌_곳으로_가면_실패(self):
        self.assertTrue(smoke.evaluate(INBOX, 307, {"location": "/somewhere"}, ""))

    def test_접수_상세_주소도_로그인_없이는_내용이_없어야_한다(self):
        self.assertIn("/inbox/00000000-0000-0000-0000-000000000000", [c.path for c in smoke.CHECKS])

    def test_인증_없이_통과시키면_실패(self):
        self.assertEqual(smoke.evaluate(CHAT, 401, {}, ""), [])
        self.assertTrue(smoke.evaluate(CHAT, 200, {}, "{}"))
        self.assertTrue(smoke.evaluate(CHAT, 500, {}, ""))

    def test_콜백이_엉뚱한_곳으로_보내면_실패(self):
        self.assertEqual(smoke.evaluate(CALLBACK, 307, {"location": "http://x/login?e=failed"}, ""), [])
        self.assertTrue(smoke.evaluate(CALLBACK, 307, {"location": "http://x/inbox"}, ""))


class _AlwaysOk(BaseHTTPRequestHandler):
    def _serve(self):
        body = "가상식당 구매팀 임시용 로그인".encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = _serve

    def log_message(self, *args):
        return


class RunTest(unittest.TestCase):
    def test_모든_요청에_200을_주는_나쁜_서버는_실패로_끝난다(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), _AlwaysOk)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        lines = []
        base = f"http://127.0.0.1:{server.server_address[1]}"
        self.assertEqual(smoke.run(base, base, timeout=5, out=lines.append), 1)
        self.assertGreater(sum(line.startswith("실패") for line in lines), 10)

    def test_연결이_안_되면_실패로_끝난다(self):
        lines = []
        with mock.patch.object(smoke, "CHECKS", smoke.CHECKS[:2]):  # 연결 거부를 점검마다 기다리면 느려서 둘만 본다
            self.assertEqual(smoke.run("http://127.0.0.1:1", "http://127.0.0.1:1", timeout=2, out=lines.append), 1)
        self.assertTrue(any("연결하지 못함" in line for line in lines))


if __name__ == "__main__":
    unittest.main()
