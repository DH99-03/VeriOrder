import json
import unittest
from types import SimpleNamespace

import anthropic
import httpx2

from vibecoding_project.adapters.anthropic_order_model import AnthropicOrderModel
from vibecoding_project.domain.order_extraction import ModelUnavailableError

ANSWER = {
    "po_number": {"value": "PO-1", "source": "S1", "ambiguous": False},
    "ship_to": {"value": "", "source": "", "ambiguous": False},
    "desired_date": {"value": "", "source": "", "ambiguous": False},
    "currency": {"value": "", "source": "", "ambiguous": False},
    "lines": [],
}


class FakeMessages:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.kwargs = response, error, None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error:
            raise self.error
        return self.response


def fake_client(response=None, error=None):
    messages = FakeMessages(response, error)
    return SimpleNamespace(messages=messages), messages


def text_response(text: str, stop_reason: str = "end_turn"):
    return SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)])


class AnthropicOrderModelTest(unittest.TestCase):
    def test_returns_parsed_json_answer(self):
        client, _ = fake_client(text_response(json.dumps(ANSWER)))
        model = AnthropicOrderModel(client, "claude-opus-5-5")
        self.assertEqual(model.extract([("S1", "발주번호는 PO-1입니다.")]), ANSWER)

    def test_request_contains_source_ids_texts_and_json_schema(self):
        client, messages = fake_client(text_response(json.dumps(ANSWER)))
        AnthropicOrderModel(client, "claude-opus-5-5").extract([("S1", "양파 50kg")])
        kwargs = messages.kwargs
        self.assertEqual(kwargs["model"], "claude-opus-5-5")
        self.assertIn("[S1] 양파 50kg", kwargs["messages"][0]["content"])
        self.assertEqual(kwargs["output_config"]["format"]["type"], "json_schema")
        self.assertNotIn("tool_choice", kwargs)

    def test_refusal_raises_model_unavailable(self):
        client, _ = fake_client(text_response("", stop_reason="refusal"))
        with self.assertRaises(ModelUnavailableError):
            AnthropicOrderModel(client, "m").extract([("S1", "x")])

    def test_truncated_answer_raises_model_unavailable(self):
        client, _ = fake_client(text_response('{"po_number": ', stop_reason="max_tokens"))
        with self.assertRaises(ModelUnavailableError):
            AnthropicOrderModel(client, "m").extract([("S1", "x")])

    def test_invalid_json_raises_model_unavailable(self):
        client, _ = fake_client(text_response("not json"))
        with self.assertRaises(ModelUnavailableError):
            AnthropicOrderModel(client, "m").extract([("S1", "x")])

    def test_api_error_is_wrapped_with_cause_and_hint(self):
        error = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://example.invalid"))
        client, _ = fake_client(error=error)
        with self.assertRaises(ModelUnavailableError) as raised:
            AnthropicOrderModel(client, "m").extract([("S1", "x")])
        self.assertIn("확인", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
