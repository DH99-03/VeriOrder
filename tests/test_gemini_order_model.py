import unittest

from vibecoding_project.adapters.gemini_client import GeminiError
from vibecoding_project.adapters.gemini_order_model import GeminiOrderModel
from vibecoding_project.domain.order_extraction import ModelUnavailableError


def field(value="", source="", ambiguous=False):
    return {"value": value, "source": source, "ambiguous": ambiguous}


class FakeClient:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = answer, error, []

    def generate_json(self, system, turns, schema):
        self.calls.append((system, turns, schema))
        if self.error:
            raise self.error
        return self.answer


ANSWER = {"po_number": field("PO-1", "[S1]"), "ship_to": field(), "desired_date": field(), "currency": field(),
          "lines": [{"product_name": field("양파", " [S2] "), "quantity": field("20", "S2"),
                     "unit": field("kg", "[S2]"), "unit_price": field()}]}


class GeminiOrderModelTest(unittest.TestCase):
    def test_sends_numbered_pieces_and_order_schema(self):
        client = FakeClient(ANSWER)
        GeminiOrderModel(client).extract([("S1", "발주번호 PO-1"), ("S2", "양파 20kg")])
        system, turns, schema = client.calls[0]
        self.assertIn("never calculate", system)
        self.assertEqual(turns, [("user", "[S1] 발주번호 PO-1\n[S2] 양파 20kg")])
        self.assertIn("lines", schema["properties"])

    def test_strips_brackets_and_spaces_from_source_ids(self):
        result = GeminiOrderModel(FakeClient(ANSWER)).extract([("S1", "x"), ("S2", "y")])
        self.assertEqual(result["po_number"]["source"], "S1")
        line = result["lines"][0]
        self.assertEqual([line[k]["source"] for k in ("product_name", "quantity", "unit", "unit_price")], ["S2", "S2", "S2", ""])
        self.assertEqual(line["product_name"]["value"], "양파")

    def test_client_error_becomes_model_unavailable_with_hint(self):
        with self.assertRaises(ModelUnavailableError) as caught:
            GeminiOrderModel(FakeClient(error=GeminiError("HTTP 429 RESOURCE_EXHAUSTED"))).extract([("S1", "x")])
        self.assertIn("LLM_API_KEY", str(caught.exception))
        self.assertIn("429", str(caught.exception))

    def test_answer_that_is_not_an_object_becomes_model_unavailable(self):
        with self.assertRaises(ModelUnavailableError):
            GeminiOrderModel(FakeClient(["not", "object"])).extract([("S1", "x")])


if __name__ == "__main__":
    unittest.main()
