import unittest

from vibecoding_project.domain.sentences import Sentence, split_sentences


class SplitSentencesTest(unittest.TestCase):
    def test_splits_lines_and_punctuation_with_one_based_index(self):
        text = "안녕하세요. 주문 드립니다.\n양파 50kg 2박스입니다."
        self.assertEqual(
            split_sentences(text),
            [
                Sentence(1, "안녕하세요."),
                Sentence(2, "주문 드립니다."),
                Sentence(3, "양파 50kg 2박스입니다."),
            ],
        )

    def test_keeps_decimal_point_inside_a_sentence(self):
        self.assertEqual(
            split_sentences("양파 1.5kg 보내 주세요."),
            [Sentence(1, "양파 1.5kg 보내 주세요.")],
        )

    def test_empty_or_blank_text_has_no_sentences(self):
        self.assertEqual(split_sentences(""), [])
        self.assertEqual(split_sentences("  \n \n"), [])


if __name__ == "__main__":
    unittest.main()
