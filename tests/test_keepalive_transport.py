import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from vibecoding_project.adapters.keepalive_transport import KeepAliveTransport

CONNECTIONS: list[object] = []


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # 연결을 유지하려면 1.1이어야 한다

    def setup(self):
        super().setup()
        CONNECTIONS.append(self.connection)

    def do_GET(self):
        body = b"" if self.path == "/empty" else json.dumps({"path": self.path}).encode()
        if self.path == "/bad":
            body = b"not json"
        self.send_response(404 if self.path == "/missing" else 200)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "keep-alive")  # 유지한다고 말해 놓고
        self.end_headers()
        self.wfile.write(body)
        if self.path == "/once":
            self.close_connection = True  # 몰래 끊는다(오래 놀아서 끊긴 연결과 같다)

    def do_POST(self):
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


class KeepAliveTransportTest(unittest.TestCase):
    def setUp(self):
        CONNECTIONS.clear()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.transport = KeepAliveTransport()

    def tearDown(self):
        self.transport.close()
        self.server.shutdown()
        self.server.server_close()

    def test_같은_서버로_여러_번_읽어도_연결은_한_번만_맺는다(self):
        for path in ("/a", "/b", "/c"):
            status, body = self.transport("GET", self.base + path, {}, None)
            self.assertEqual((status, body), (200, {"path": path}))
        self.assertEqual(len(CONNECTIONS), 1)

    def test_서버가_연결을_끊어도_읽기는_새_연결로_다시_시도한다(self):
        self.transport("GET", self.base + "/once", {}, None)
        status, body = self.transport("GET", self.base + "/after", {}, None)
        self.assertEqual((status, body), (200, {"path": "/after"}))
        self.assertEqual(len(CONNECTIONS), 2)

    def test_오류_상태와_빈_본문과_JSON이_아닌_본문도_깨지지_않는다(self):
        self.assertEqual(self.transport("GET", self.base + "/missing", {}, None)[0], 404)
        self.assertEqual(self.transport("GET", self.base + "/empty", {}, None), (200, None))
        self.assertEqual(self.transport("GET", self.base + "/bad", {}, None), (200, None))

    def test_쓰기는_연결이_끊겨도_다시_보내지_않고_오류를_올린다(self):
        self.transport("GET", self.base + "/once", {}, None)  # 서버가 몰래 연결을 닫는다
        with self.assertRaises(Exception):
            self.transport("POST", self.base + "/x", {}, b"{}")


if __name__ == "__main__":
    unittest.main()
