"""Vercel 서버 함수의 모양을 확인한다.

두 가지를 구조로 막는다.
1. Vercel은 소스에서 `class handler(BaseHTTPRequestHandler)`를 글자 그대로 찾아 함수로 만든다. `handler = make_handler(...)`처럼
   대입하면 조용히 건너뛰어 배포에서 404가 된다(2026-10-28 운영에서 6개 함수가 404).
2. Hobby 플랜은 한 배포에 서버 함수를 12개까지만 받는다(같은 날 화면이 합쳐져 14개가 되어 배포가 막혔다). 그래서 /api/<이름>은
   함수 하나(api/index.py)가 받아 routes/<이름>.py로 넘기고, api/ 안의 함수 파일 수는 작게 묶어 둔다.
단위 시험은 이 문제들을 못 잡아서 파일 모양을 직접 확인하고, 실제로 서버를 띄워 404가 아닌 JSON이 오는지도 본다."""
import ast
import http.client
import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.index import handler  # noqa: E402
from vibecoding_project.routes.router import ROUTES, route_name  # noqa: E402

API_FILES = sorted((ROOT / "api").glob("*.py"))
ROUTE_FILES = {p.stem for p in (ROOT / "src" / "vibecoding_project" / "routes").glob("*.py") if p.stem not in {"__init__", "router"}}
# api/ 안의 함수 파일 수 상한. 화면(Next.js)의 서버 경로도 같은 12개에 들어가므로 Python 쪽은 작게 둔다
MAX_API_FUNCTION_FILES = 4
# 설정을 채워 두면 서버 함수가 연결 없이 만들어지고, 요청은 인증·방식 확인에서 JSON으로 거절된다(네트워크를 쓰지 않는다)
DUMMY_ENV = {
    "NEXT_PUBLIC_SUPABASE_URL": "https://example.invalid", "NEXT_PUBLIC_SUPABASE_ANON_KEY": "placeholder",
    "SUPABASE_SERVICE_ROLE_KEY": "placeholder", "LLM_API_KEY": "placeholder", "LLM_MODEL": "placeholder",
    "CRON_SECRET": "placeholder", "GOOGLE_OAUTH_CLIENT_ID": "placeholder", "GOOGLE_OAUTH_CLIENT_SECRET": "placeholder",
    "APP_BASE_URL": "https://app.example.invalid",
}
POST_ONLY = ("mail_upload", "request_decide", "request_register", "agreement_save", "chat", "gmail_connect_start")


def top_level(path: Path):
    return ast.parse(path.read_text(encoding="utf-8")).body


class FileShapeTest(unittest.TestCase):
    def test_api_has_the_router_and_the_cron_function_only(self):
        self.assertEqual([p.name for p in API_FILES], ["collect_market.py", "index.py"])

    def test_api_function_files_stay_few_because_hobby_allows_twelve_functions(self):
        self.assertLessEqual(len(API_FILES), MAX_API_FUNCTION_FILES, "Hobby 플랜은 한 배포에 서버 함수 12개까지라서 api/에 파일을 늘리지 말고 routes/에 더하세요.")

    def test_every_function_file_defines_the_class_handler_literally(self):
        broken = []
        for path in API_FILES:
            classes = [n for n in top_level(path) if isinstance(n, ast.ClassDef) and n.name == "handler"]
            literal = any(isinstance(base, ast.Name) and base.id == "BaseHTTPRequestHandler" for c in classes for base in c.bases)
            if not literal:
                broken.append(path.name)
        self.assertEqual(broken, [], "Vercel이 함수로 만들지 못합니다. `class handler(BaseHTTPRequestHandler):`를 파일에 직접 쓰세요.")

    def test_no_function_file_assigns_handler_by_a_call(self):
        assigned = [p.name for p in API_FILES for n in top_level(p)
                    if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "handler" for t in n.targets)]
        self.assertEqual(assigned, [])


class RouteTableTest(unittest.TestCase):
    def test_route_names_match_the_files_in_routes(self):
        self.assertEqual(set(ROUTES), ROUTE_FILES, "ROUTES 이름표와 routes/<이름>.py가 어긋났습니다.")

    def test_every_route_module_has_serve(self):
        import importlib

        for name in sorted(ROUTES):
            with self.subTest(name):
                self.assertTrue(callable(importlib.import_module(f"vibecoding_project.routes.{name}").serve))

    def test_vercel_json_rewrites_api_names_to_the_router(self):
        config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
        self.assertIn({"source": "/api/:fn", "destination": "/api/index"}, config["rewrites"])
        self.assertIn("/api/collect_market", [cron["path"] for cron in config["crons"]])  # 크론이 직접 부르는 함수는 따로 둔다

    def test_route_name_comes_from_the_fn_query_or_the_last_path_segment(self):
        self.assertEqual(route_name("/api/index?fn=chat"), "chat")
        self.assertEqual(route_name("/api/index?x=1&fn=price_card&customer_id=c"), "price_card")
        self.assertEqual(route_name("/api/chat"), "chat")
        self.assertEqual(route_name("/api/chat/?a=1"), "chat")
        self.assertEqual(route_name("/api/index"), "index")

    def test_importing_the_router_does_not_load_the_heavy_modules(self):
        code = "import sys; import api.index; print('anthropic' in sys.modules, 'langgraph' in sys.modules, 'openpyxl' in sys.modules)"
        result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                                env={**os.environ, "PYTHONPATH": f"{ROOT}{os.pathsep}{ROOT / 'src'}"}, timeout=60)
        self.assertEqual(result.stdout.strip(), "False False False", result.stderr)


class ServedTest(unittest.TestCase):
    """실제로 서버를 띄워 요청했을 때 404 HTML이 아니라 우리 함수의 JSON(또는 이동) 응답이 오는지 본다. 리디렉션은 따라가지 않는다."""

    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.env = mock.patch.dict(os.environ, DUMMY_ENV)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.server.shutdown()
        self.server.server_close()

    def call(self, path: str, method: str = "GET", body: bytes | None = None):
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        try:
            connection.request(method, path, body=body)
            response = connection.getresponse()
            return response.status, response.getheader("Content-Type", ""), response.getheader("Location", ""), response.read()
        finally:
            connection.close()

    def test_every_route_answers_through_both_the_original_path_and_the_rewritten_form(self):
        for name in sorted(ROUTES):
            for path in (f"/api/{name}", f"/api/index?fn={name}"):
                with self.subTest(path):
                    status, content_type, _, _ = self.call(path)
                    self.assertNotEqual(status, 404)
                    self.assertNotEqual(status, 501)  # 지원하지 않는 방식(HTML)이 아니다
                    self.assertTrue(content_type.startswith("application/json") or status == 302, content_type)

    def test_post_only_routes_answer_405_json_to_get(self):
        for name in POST_ONLY:
            with self.subTest(name):
                status, content_type, _, body = self.call(f"/api/{name}")
                self.assertEqual(status, 405)
                self.assertIn("application/json", content_type)
                self.assertIn("error", json.loads(body))

    def test_health_answers_ok(self):
        status, _, _, body = self.call("/api/index?fn=health")
        self.assertEqual((status, json.loads(body)), (200, {"status": "ok"}))

    def test_get_only_routes_refuse_other_methods_with_405_json(self):
        for name in ("health", "gmail_poll", "gmail_connect_callback"):
            with self.subTest(name):
                status, content_type, _, body = self.call(f"/api/{name}", "POST", b"{}")
                self.assertEqual(status, 405)
                self.assertIn("application/json", content_type)
                self.assertIn("error", json.loads(body))

    def test_gmail_poll_without_the_secret_is_401(self):
        status, _, _, body = self.call("/api/gmail_poll")
        self.assertEqual(status, 401)
        self.assertIn("error", json.loads(body))

    def test_the_query_reaches_the_route_after_the_fn_name(self):
        # 구글이 돌려보내는 쿼리(error=...)가 길잡이를 거쳐도 연결 함수에 그대로 닿는다
        status, _, location, _ = self.call("/api/index?fn=gmail_connect_callback&error=access_denied&state=x")
        self.assertEqual(status, 302)
        self.assertTrue(location.endswith("/settings/mail?gmail=denied"), location)

    def test_price_card_keeps_its_own_query_and_no_store_header(self):
        status, content_type, _, _ = self.call("/api/index?fn=price_card&customer_id=c&product_id=p")
        self.assertEqual(status, 401)
        self.assertIn("application/json", content_type)

    def test_unknown_names_are_404_json_and_never_imported(self):
        for path in ("/api/nope", "/api/index", "/api/index?fn=../x", "/api/index?fn=router", "/api/index?fn=__init__", "/api/"):
            with self.subTest(path):
                status, content_type, _, body = self.call(path)
                self.assertEqual(status, 404)
                self.assertIn("application/json", content_type)
                self.assertNotIn("nope", body.decode())  # 입력을 되돌려 보여 주지 않는다

    def test_missing_settings_still_answer_json_without_values(self):
        with mock.patch.dict(os.environ, {name: "" for name in DUMMY_ENV}):
            status, content_type, _, body = self.call("/api/mail_upload", "POST", b"x")
        self.assertEqual(status, 500)
        self.assertIn("application/json", content_type)
        self.assertIn(b"NEXT_PUBLIC_SUPABASE_URL", body)


if __name__ == "__main__":
    unittest.main()
