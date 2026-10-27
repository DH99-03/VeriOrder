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

    def test_normal_fixture_positions_are_frozen(self):
        """저장된 근거("3번째 문장")가 나중에 다른 문장을 가리키지 않도록 나누는 규칙을 고정한다.
        이 시험이 깨지면 이미 저장된 근거 위치가 어긋난다. 규칙을 바꾸려면 다시 추출해야 한다."""
        body = (
            "안녕하세요, 가상식당 구매팀입니다. 아래와 같이 주문 드립니다.\n"
            "발주번호는 PO-2026-0511입니다. 납품지는 서울 본점이고 희망 납기는 5월 14일입니다.\n"
            "양파 50kg 2박스, 단가 1,200원/kg 입니다.\n"
            "대파 10kg 1박스, 단가 2,500원/kg 입니다.\n"
            "확인 부탁드립니다.\n"
        )
        self.assertEqual(
            [(s.index, s.text) for s in split_sentences(body)],
            [
                (1, "안녕하세요, 가상식당 구매팀입니다."),
                (2, "아래와 같이 주문 드립니다."),
                (3, "발주번호는 PO-2026-0511입니다."),
                (4, "납품지는 서울 본점이고 희망 납기는 5월 14일입니다."),
                (5, "양파 50kg 2박스, 단가 1,200원/kg 입니다."),
                (6, "대파 10kg 1박스, 단가 2,500원/kg 입니다."),
                (7, "확인 부탁드립니다."),
            ],
        )

    def test_empty_or_blank_text_has_no_sentences(self):
        self.assertEqual(split_sentences(""), [])
        self.assertEqual(split_sentences("  \n \n"), [])


if __name__ == "__main__":
    unittest.main()
