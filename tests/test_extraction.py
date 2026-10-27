import unittest

from vibecoding_project.domain.extraction import ExtractedField, SourceRef


class ExtractedFieldTest(unittest.TestCase):
    def test_value_with_source_needs_no_review(self):
        field = ExtractedField("양파", SourceRef("body", "3번째 문장"))
        self.assertFalse(field.needs_review)

    def test_missing_value_needs_review(self):
        self.assertTrue(ExtractedField(None, None).needs_review)

    def test_ambiguous_value_needs_review(self):
        field = ExtractedField("10", SourceRef("body", "2번째 문장"), ambiguous=True)
        self.assertTrue(field.needs_review)


if __name__ == "__main__":
    unittest.main()
