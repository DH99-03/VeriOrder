"""Vercel 서버 함수 파일(api/*.py)의 모양을 확인한다.

Vercel은 소스에서 `class handler(BaseHTTPRequestHandler)`를 글자 그대로 찾아 함수로 만든다. `handler = make_handler(...)`처럼
대입한 handler는 조용히 건너뛰어 배포에서 404가 된다(2026-10-28 운영에서 6개 함수가 404). 단위 시험은 이 문제를 못 잡아서
파일 모양을 직접 확인하고, 실제로 서버를 띄워 404가 아닌 JSON이 오는지도 본다."""
import ast
import importlib.util
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
API_FILES = sorted((ROOT / "api").glob("*.py"))
# 설정을 채워 두면 서버 함수가 연결 없이 만들어지고, GET 요청은 인증·방식 확인에서 JSON으로 거절된다(네트워크를 쓰지 않는다)
DUMMY_ENV = {
    "NEXT_PUBLIC_SUPABASE_URL": "https://example.invalid", "NEXT_PUBLIC_SUPABASE_ANON_KEY": "placeholder",
    "SUPABASE_SERVICE_ROLE_KEY": "placeholder", "LLM_API_KEY": "placeholder", "LLM_MODEL": "placeholder",
}
MUST_ANSWER_JSON = ("mail_upload", "request_decide", "request_register", "agreement_save", "chat", "gmail_connect_start")


def top_level(path: Path):
    return ast.parse(path.read_text(encoding="utf-8")).body


class FileShapeTest(unittest.TestCase):
    def test_there_are_api_functions(self):
        self.assertGreaterEqual(len(API_FILES), 9)

    def test_every_function_file_defines_the_class_handler_literally(self):
        broken = []
        for path in API_FILES:
            classes = [n for n in top_level(path) if isinstance(n, ast.ClassDef) and n.name == "handler"]
            literal = any(isinstance(base, ast.Name) and base.id == "BaseHTTPRequestHandler" for c in classes for base in c.bases)
            if not literal:
                broken.append(path.name)
        self.assertEqual(broken, [], "Vercel이 함수로 만들지 못합니다. `class handler(BaseHTTPRequestHandler):`를 파일에 직접 쓰고 처리는 entrypoints/http.py의 serve_request에 넘기세요.")

    def test_no_function_file_assigns_handler_by_a_call(self):
        assigned = [p.name for p in API_FILES for n in top_level(p)
                    if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "handler" for t in n.targets)]
        self.assertEqual(assigned, [])


def load(path: Path):
    spec = importlib.util.spec_from_file_location(f"api_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ServedTest(unittest.TestCase):
    """실제로 서버를 띄워 GET을 보냈을 때 404 HTML이 아니라 우리 함수의 JSON 응답이 오는지 본다."""

    def get(self, name: str):
        module = load(ROOT / "api" / f"{name}.py")
        self.assertTrue(issubclass(module.handler, BaseHTTPRequestHandler))
        server = ThreadingHTTPServer(("127.0.0.1", 0), module.handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            try:
                response = urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}/api/{name}", timeout=10)
            except urllib.error.HTTPError as error:
                response = error
            return response.status if hasattr(response, "status") else response.code, response.headers.get("Content-Type", ""), response.read()
        finally:
            server.shutdown()
            server.server_close()

    def test_the_functions_that_were_404_in_production_answer_with_json(self):
        with mock.patch.dict(os.environ, DUMMY_ENV):
            for name in MUST_ANSWER_JSON:
                with self.subTest(name):
                    status, content_type, body = self.get(name)
                    self.assertNotEqual(status, 404)
                    self.assertIn("application/json", content_type)
                    self.assertIsInstance(json.loads(body), dict)

    def test_a_get_on_the_post_only_functions_is_405_json(self):
        with mock.patch.dict(os.environ, DUMMY_ENV):
            for name in ("mail_upload", "request_decide", "request_register", "agreement_save", "chat"):
                with self.subTest(name):
                    status, _, body = self.get(name)
                    self.assertEqual(status, 405)
                    self.assertIn("error", json.loads(body))

    def test_missing_settings_still_answer_json_without_values(self):
        cleared = {name: "" for name in DUMMY_ENV}
        with mock.patch.dict(os.environ, cleared):
            status, content_type, body = self.get("mail_upload")
        self.assertEqual(status, 500)
        self.assertIn("application/json", content_type)
        self.assertIn(b"NEXT_PUBLIC_SUPABASE_URL", body)


if __name__ == "__main__":
    unittest.main()
