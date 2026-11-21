import json
import unittest

from vibecoding_project.adapters.gemini_client import GeminiClient, GeminiError

SCHEMA = {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"]}


def ok_body(text: str, finish: str = "STOP") -> bytes:
    return json.dumps({"candidates": [{"finishReason": finish, "content": {"parts": [{"text": text}]}}]}).encode()


class FakeTransport:
    def __init__(self, status=200, body=b"{}", error=None):
        self.status, self.body, self.error, self.calls = status, body, error, []

    def __call__(self, url, headers, body, timeout):
        self.calls.append({"url": url, "headers": headers, "body": json.loads(body), "timeout": timeout})
        if self.error:
            raise self.error
        return self.status, self.body


class GeminiClientTest(unittest.TestCase):
    def test_returns_parsed_json(self):
        transport = FakeTransport(body=ok_body('{"a": "x"}'))
        client = GeminiClient("KEY", "gemini-3.5-flash-lite", transport=transport)
        self.assertEqual(client.generate_json("sys", [("user", "q")], SCHEMA), {"a": "x"})

    def test_request_has_model_key_header_schema_and_roles(self):
        transport = FakeTransport(body=ok_body('{"a": "x"}'))
        GeminiClient("KEY", "gemini-3.5-flash-lite", transport=transport, timeout=7).generate_json(
            "규칙", [("user", "질문"), ("model", "답"), ("user", "다음")], SCHEMA)
        call = transport.calls[0]
        self.assertIn("/models/gemini-3.5-flash-lite:generateContent", call["url"])
        self.assertNotIn("KEY", call["url"])  # 키는 주소에 싣지 않는다(로그에 남지 않게)
        self.assertEqual(call["headers"]["x-goog-api-key"], "KEY")
        self.assertEqual(call["body"]["systemInstruction"]["parts"][0]["text"], "규칙")
        self.assertEqual([c["role"] for c in call["body"]["contents"]], ["user", "model", "user"])
        config = call["body"]["generationConfig"]
        self.assertEqual(config["responseMimeType"], "application/json")
        self.assertEqual(config["responseJsonSchema"], SCHEMA)
        self.assertEqual(call["timeout"], 7)

    def test_http_error_raises_without_key_in_message(self):
        body = json.dumps({"error": {"status": "RESOURCE_EXHAUSTED", "message": "quota KEY"}}).encode()
        client = GeminiClient("KEY", "m", transport=FakeTransport(status=429, body=body))
        with self.assertRaises(GeminiError) as caught:
            client.generate_json("s", [("user", "q")], SCHEMA)
        self.assertIn("429", str(caught.exception))
        self.assertIn("RESOURCE_EXHAUSTED", str(caught.exception))
        self.assertNotIn("KEY", str(caught.exception))

    def test_network_error_raises_gemini_error(self):
        client = GeminiClient("KEY", "m", transport=FakeTransport(error=OSError("timed out")))
        with self.assertRaises(GeminiError):
            client.generate_json("s", [("user", "q")], SCHEMA)

    def test_unfinished_answer_raises(self):
        client = GeminiClient("KEY", "m", transport=FakeTransport(body=ok_body('{"a": "x"', finish="MAX_TOKENS")))
        with self.assertRaises(GeminiError):
            client.generate_json("s", [("user", "q")], SCHEMA)

    def test_blocked_answer_without_candidates_raises(self):
        body = json.dumps({"promptFeedback": {"blockReason": "SAFETY"}}).encode()
        client = GeminiClient("KEY", "m", transport=FakeTransport(body=body))
        with self.assertRaises(GeminiError):
            client.generate_json("s", [("user", "q")], SCHEMA)

    def test_non_json_answer_raises(self):
        client = GeminiClient("KEY", "m", transport=FakeTransport(body=ok_body("안녕하세요")))
        with self.assertRaises(GeminiError):
            client.generate_json("s", [("user", "q")], SCHEMA)


if __name__ == "__main__":
    unittest.main()
