import json
import unittest
from pathlib import Path

from vibecoding_project.domain.extraction import (
    ExtractedField,
    ExtractedLine,
    ExtractedOrder,
    SourceRef,
)
from vibecoding_project.domain.extraction_json import (
    ExtractionFormatError,
    order_from_dict,
    order_to_dict,
)

EXTRACTION_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "extraction"
SCHEMA = json.loads((EXTRACTION_DIR / "extraction.schema.json").read_text(encoding="utf-8"))
EMPTY = {"value": None, "source": None, "ambiguous": False}
FILLED = {"value": "양파", "source": {"kind": "body", "location": "1번째 문장"}, "ambiguous": False}


def minimal() -> dict:
    return {
        "sender_address": {
            "value": "a@sample.example",
            "source": {"kind": "header", "location": "From"},
            "ambiguous": False,
        },
        "po_number": EMPTY,
        "ship_to": EMPTY,
        "desired_date": EMPTY,
        "currency": EMPTY,
        "lines": [
            {"product_name": FILLED, "quantity": EMPTY, "unit": EMPTY, "unit_price": EMPTY},
        ],
    }


class ExampleFilesTest(unittest.TestCase):
    def test_every_example_round_trips_unchanged(self):
        examples = sorted(EXTRACTION_DIR.glob("example_*.json"))
        self.assertGreaterEqual(len(examples), 3)
        for path in examples:
            with self.subTest(path.name):
                data = json.loads(path.read_text(encoding="utf-8"))
                expected = {key: value for key, value in data.items() if key != "_fixture"}
                self.assertEqual(order_to_dict(order_from_dict(data)), expected)


class SchemaAgreementTest(unittest.TestCase):
    def test_keys_match_the_confirmed_schema(self):
        out = order_to_dict(order_from_dict(minimal()))
        self.assertEqual(set(out), set(SCHEMA["required"]))
        line_required = set(SCHEMA["properties"]["lines"]["items"]["required"])
        self.assertEqual(set(out["lines"][0]), line_required)

    def test_source_kinds_match_the_schema_enum(self):
        kinds = SCHEMA["$defs"]["source"]["properties"]["kind"]["enum"]
        for kind in kinds:
            data = minimal()
            data["po_number"] = {"value": "x", "source": {"kind": kind, "location": "a"}, "ambiguous": False}
            self.assertEqual(order_from_dict(data).po_number.source, SourceRef(kind, "a"))

    def test_output_is_plain_json(self):
        text = json.dumps(order_to_dict(order_from_dict(minimal())), ensure_ascii=False)
        self.assertEqual(order_to_dict(order_from_dict(json.loads(text))), order_to_dict(order_from_dict(minimal())))


class SerializeTest(unittest.TestCase):
    def test_object_to_dict_and_back(self):
        sender = ExtractedField("a@sample.example", SourceRef("header", "From"))
        unknown_source = ExtractedField("PO-1", None, ambiguous=True)
        line = ExtractedLine(
            ExtractedField("양파", SourceRef("body", "3번째 문장")),
            ExtractedField("50", SourceRef("xlsx", "주문!B2")),
            ExtractedField(None, None),
            ExtractedField("1,200", SourceRef("pdf", "2쪽")),
        )
        order = ExtractedOrder(sender, unknown_source, ExtractedField(None, None), ExtractedField(None, None), ExtractedField(None, None), (line,))
        again = order_from_dict(order_to_dict(order))
        self.assertEqual(again, order)
        self.assertEqual(order_to_dict(order)["po_number"], {"value": "PO-1", "source": None, "ambiguous": True})


class InvalidInputTest(unittest.TestCase):
    def assert_rejected(self, data, *words):
        with self.assertRaises(ExtractionFormatError) as raised:
            order_from_dict(data)
        for word in words:
            self.assertIn(word, str(raised.exception))

    def test_missing_header_field(self):
        data = minimal()
        del data["currency"]
        self.assert_rejected(data, "currency", "확인")

    def test_value_missing_but_source_present_is_a_contradiction(self):
        data = minimal()
        data["po_number"] = {"value": None, "source": {"kind": "body", "location": "1번째 문장"}, "ambiguous": False}
        self.assert_rejected(data, "po_number")

    def test_unknown_source_kind(self):
        data = minimal()
        data["po_number"] = {"value": "x", "source": {"kind": "image", "location": "a"}, "ambiguous": False}
        self.assert_rejected(data, "kind")

    def test_empty_location(self):
        data = minimal()
        data["po_number"] = {"value": "x", "source": {"kind": "body", "location": ""}, "ambiguous": False}
        self.assert_rejected(data, "location")

    def test_ambiguous_must_be_boolean(self):
        data = minimal()
        data["po_number"] = {"value": "x", "source": None, "ambiguous": "true"}
        self.assert_rejected(data, "ambiguous")

    def test_value_must_be_string_not_number(self):
        data = minimal()
        data["lines"][0]["quantity"] = {"value": 50, "source": None, "ambiguous": False}
        self.assert_rejected(data, "quantity")

    def test_unknown_extra_field_in_line_is_rejected(self):
        data = minimal()
        data["lines"][0]["product_id"] = "P001"
        self.assert_rejected(data, "product_id")

    def test_lines_must_be_a_list(self):
        data = minimal()
        data["lines"] = "none"
        self.assert_rejected(data, "lines")

    def test_not_an_object(self):
        self.assert_rejected(["not", "an", "object"])


if __name__ == "__main__":
    unittest.main()
