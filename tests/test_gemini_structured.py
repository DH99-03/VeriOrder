import unittest

from vibecoding_project.adapters.claude_classifier import ClaudeClassifier
from vibecoding_project.adapters.gemini_client import GeminiError
from vibecoding_project.adapters.gemini_structured import GeminiStructured, build_gemini_classifier, build_gemini_draft_composer
from vibecoding_project.domain.chat import ChatIntent
from vibecoding_project.domain.chat_ports import ClassifierUnavailableError
from pydantic import BaseModel


class _Answer(BaseModel):
    subject: str
    body: str


class FakeClient:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = answer, error, []

    def generate_json(self, system, turns, schema):
        self.calls.append((system, turns, schema))
        if self.error:
            raise self.error
        return self.answer


class GeminiStructuredTest(unittest.TestCase):
    def test_splits_system_and_maps_roles(self):
        client = FakeClient({"subject": "s", "body": "b"})
        result = GeminiStructured(client, _Answer).invoke([("system", "규칙"), ("human", "질문"), ("ai", "답"), ("human", "다음")])
        system, turns, schema = client.calls[0]
        self.assertEqual(system, "규칙")
        self.assertEqual(turns, [("user", "질문"), ("model", "답"), ("user", "다음")])
        self.assertEqual(schema["required"], ["subject", "body"])
        self.assertEqual(result, {"subject": "s", "body": "b"})

    def test_classifier_uses_gemini_answer(self):
        client = FakeClient({"intent": "current_value", "customer_text": "가상식당", "product_text": "양파", "kind": "unit_price"})
        classifier = ClaudeClassifier(GeminiStructured(client, _schema_of_classifier()))
        result = classifier.classify("가상식당 양파 단가?", [])
        self.assertEqual(result.intent, ChatIntent.CURRENT_VALUE)
        self.assertEqual(result.customer_text, "가상식당")

    def test_client_error_becomes_classifier_unavailable(self):
        classifier = ClaudeClassifier(GeminiStructured(FakeClient(error=GeminiError("HTTP 500")), _schema_of_classifier()))
        with self.assertRaises(ClassifierUnavailableError):
            classifier.classify("질문", [])

    def test_builders_make_classifier_and_composer_without_network(self):
        self.assertTrue(hasattr(build_gemini_classifier("KEY", "m"), "classify"))
        self.assertTrue(hasattr(build_gemini_draft_composer("KEY", "m"), "compose"))


def _schema_of_classifier():
    from vibecoding_project.adapters.claude_classifier import _Schema

    return _Schema


if __name__ == "__main__":
    unittest.main()
