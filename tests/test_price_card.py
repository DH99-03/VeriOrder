import unittest
from datetime import date
from decimal import Decimal

from vibecoding_project.domain.price_card import (
    ALWAYS_UNKNOWN,
    PriceCardError,
    Verdict,
    assess,
    baseline,
    build_price_card,
    to_base_price,
)

# 시험 자료 P2(양파 급등): 최근 3일 (1,650 + 1,820 + 1,850) ÷ 3 = 1,773.33...
SPIKE = [
    (date(2026, 10, 20), Decimal("1500")),
    (date(2026, 10, 24), Decimal("1650")),
    (date(2026, 10, 25), Decimal("1820")),
    (date(2026, 10, 26), Decimal("1850")),
]


def flat(price, days=5):
    return [(date(2026, 10, 20 + i), Decimal(price)) for i in range(days)]


class ToBasePriceTest(unittest.TestCase):
    def test_환산(self):
        # 20개 21,200원, 20개 = 8kg → 2,650원/kg
        self.assertEqual(to_base_price(Decimal("21200"), Decimal("8")), Decimal("2650"))

    def test_환산값이_0_이하면_거부(self):
        with self.assertRaises(PriceCardError):
            to_base_price(Decimal("100"), Decimal("0"))


class BaselineTest(unittest.TestCase):
    def test_최근_3일_평균(self):
        base = baseline(SPIKE, 3)
        self.assertEqual(round(base.value, 2), Decimal("1773.33"))
        self.assertEqual((base.days_used, base.last_date), (3, date(2026, 10, 26)))
        self.assertTrue(base.enough)

    def test_입력_순서와_상관없다(self):
        self.assertEqual(baseline(list(reversed(SPIKE)), 3), baseline(SPIKE, 3))

    def test_모자라면_있는_만큼만_쓰고_드러낸다(self):
        base = baseline(SPIKE[:2], 3)
        self.assertEqual((base.days_used, base.days_requested, base.enough), (2, 3, False))

    def test_until_이후는_쓰지_않는다(self):
        self.assertEqual(baseline(SPIKE, 3, until=date(2026, 10, 24)).last_date, date(2026, 10, 24))

    def test_자료가_없으면_None(self):
        self.assertIsNone(baseline([], 3))

    def test_일수가_1_미만이면_거부(self):
        with self.assertRaises(PriceCardError):
            baseline(SPIKE, 0)


class AssessTest(unittest.TestCase):
    def setUp(self):
        self.base = baseline(flat("1000"), 3)

    def test_범위_안은_정상(self):
        self.assertEqual(assess(Decimal("1050"), self.base, Decimal("10")).verdict, Verdict.NORMAL)

    def test_범위_밖은_경고(self):
        self.assertEqual(assess(Decimal("1101"), self.base, Decimal("10")).verdict, Verdict.WARNING)
        self.assertEqual(assess(Decimal("899"), self.base, Decimal("10")).verdict, Verdict.WARNING)

    def test_경계는_정상(self):
        # spec EC-13, Q-4: 허용 오차와 정확히 같으면 정상
        self.assertEqual(assess(Decimal("1100"), self.base, Decimal("10")).verdict, Verdict.NORMAL)
        self.assertEqual(assess(Decimal("900"), self.base, Decimal("10")).verdict, Verdict.NORMAL)

    def test_편차와_권장_범위(self):
        a = assess(Decimal("1100"), self.base, Decimal("10"))
        self.assertEqual((a.deviation, a.low, a.high), (Decimal("0.1"), Decimal("900"), Decimal("1100")))

    def test_잘못된_입력은_거부(self):
        with self.assertRaises(PriceCardError):
            assess(Decimal("0"), self.base, Decimal("10"))
        with self.assertRaises(PriceCardError):
            assess(Decimal("1000"), self.base, Decimal("-1"))


class BuildPriceCardTest(unittest.TestCase):
    def test_양파_급등_P2(self):
        card = build_price_card(Decimal("1500"), SPIKE, days=3, tolerance_pct=Decimal("10"))
        self.assertEqual(card.assessment.verdict, Verdict.WARNING)  # 1,500은 하한 약 1,596 아래
        self.assertTrue(card.assessment.deviation < 0)
        self.assertEqual(card.unknown, ALWAYS_UNKNOWN)
        self.assertIn("자동으로 바꾸지 않습니다", card.note)

    def test_추이는_그날까지의_기준가로_낸다(self):
        card = build_price_card(Decimal("1500"), SPIKE, days=3, tolerance_pct=Decimal("10"))
        self.assertEqual([p.day for p in card.trend], [d for d, _ in SPIKE])
        self.assertEqual(card.trend[0].baseline, Decimal("1500"))  # 첫날은 그날 값 하나뿐

    def test_시세가_없으면_비교하지_않고_이유를_적는다(self):
        card = build_price_card(Decimal("1500"), [], days=3, tolerance_pct=Decimal("10"))
        self.assertIsNone(card.assessment)
        self.assertIn("시세 자료 없음", card.unknown)

    def test_단위_불일치면_비교하지_않는다(self):
        card = build_price_card(Decimal("1500"), SPIKE, days=3, tolerance_pct=Decimal("10"), unit_mismatch=True)
        self.assertIsNone(card.baseline)
        self.assertTrue(any("단위 불일치" in u for u in card.unknown))

    def test_허용_오차가_없으면_판정하지_않는다(self):
        card = build_price_card(Decimal("1500"), SPIKE, days=3, tolerance_pct=None)
        self.assertIsNone(card.assessment)
        self.assertIsNotNone(card.baseline)
        self.assertTrue(any("허용 오차 미설정" in u for u in card.unknown))

    def test_일수가_모자라면_불안정하다고_알린다(self):
        card = build_price_card(Decimal("1500"), SPIKE[:2], days=3, tolerance_pct=Decimal("10"))
        self.assertTrue(any("불안정" in u for u in card.unknown))


if __name__ == "__main__":
    unittest.main()
