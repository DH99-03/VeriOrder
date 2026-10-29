import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from tests.test_entrypoints import request
from vibecoding_project.domain.market import MarketReading, ReadStatus, StoredReading
from vibecoding_project.domain.price_card_lookup import AgreedPrice, CardSettings, MarketLink
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.auth import AuthError, Caller
from vibecoding_project.entrypoints.http import dispatch
from vibecoding_project.entrypoints.price_card import PriceCardDependencies, price_card

CUSTOMER, PRODUCT = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
QUERY = {"customer_id": CUSTOMER, "product_id": PRODUCT}
FETCHED = datetime(2026, 10, 28, 1, 0, tzinfo=timezone.utc)
LINK = MarketLink("kamis", "245:00:04", "kg", Decimal(1))


def agreed(price="24000", quantity="3", base_quantity="30"):
    """박스당 24,000원, 3박스 = 30kg이면 기본 단위(kg)당 2,400원이다."""
    return AgreedPrice(CUSTOMER, "가상 거래처", PRODUCT, "가상 양파", "kg", "SO-000001", FETCHED,
                       Decimal(price), None if quantity is None else Decimal(quantity), Decimal(base_quantity))


def readings(values, unit="kg", status=ReadStatus.READ):
    """values의 마지막이 가장 최근 기준일이다."""
    last = len(values)
    return [StoredReading(MarketReading("kamis", "245:00:04", date(2026, 10, 28) - timedelta(days=last - i), status,
                                        Decimal(v) if status is ReadStatus.READ else None, unit),
                          FETCHED - timedelta(days=last - i)) for i, v in enumerate(values, 1)]


class FakeSource:
    def __init__(self, agreed_price=None, settings=None, link=LINK, history=None):
        self.agreed_price = agreed() if agreed_price is None else agreed_price
        self.card_settings = settings or CardSettings(Decimal(10), 3, None)
        self.link, self.rows = link, history if history is not None else readings(["2400", "2400", "2400"])
        self.asked = []

    def latest_agreed(self, customer_id, product_id):
        self.asked.append((customer_id, product_id))
        return None if self.agreed_price is False else self.agreed_price

    def settings(self):
        return self.card_settings

    def market_link(self, product_id, adapter):
        return self.link

    def history(self, source, item_code):
        return self.rows


def authenticate_as(role):
    def authenticate(header):
        if header != "Bearer GOOD":
            raise AuthError(401, "로그인이 필요합니다")
        return Caller("u-1", role, "GOOD")

    return authenticate


def get(source, role=Role.MANAGEMENT, query=QUERY, header="Bearer GOOD", method="GET"):
    deps = PriceCardDependencies(authenticate_as(role), lambda caller: source)
    return dispatch(lambda r: price_card(r, query, deps), request(method, {"Authorization": header} if header else {}))


class PermissionTest(unittest.TestCase):
    def test_경영과_일반은_읽을_수_있다(self):
        for role in (Role.MANAGEMENT, Role.GENERAL):
            with self.subTest(role=role):
                self.assertEqual(get(FakeSource(), role).status, 200)

    def test_관리자는_403이고_DB를_읽지_않는다(self):
        source = FakeSource()
        response = get(source, Role.ADMIN)
        self.assertEqual(response.status, 403)
        self.assertEqual(source.asked, [])
        self.assertIn("관리자", response.body["error"])

    def test_로그인_토큰이_없거나_틀리면_401(self):
        self.assertEqual(get(FakeSource(), header=None).status, 401)
        self.assertEqual(get(FakeSource(), header="Bearer BAD").status, 401)

    def test_읽기_전용이라_GET이_아니면_405(self):
        self.assertEqual(get(FakeSource(), method="POST").status, 405)


class ParameterTest(unittest.TestCase):
    def test_거래처나_상품이_없거나_UUID가_아니면_400이고_DB를_읽지_않는다(self):
        for query in ({}, {"customer_id": CUSTOMER}, {"product_id": PRODUCT}, {**QUERY, "product_id": "x&select=*"}):
            with self.subTest(query=query):
                source = FakeSource()
                self.assertEqual(get(source, query=query).status, 400)
                self.assertEqual(source.asked, [])


class CardTest(unittest.TestCase):
    def test_정상이면_편차와_권장_범위와_근거가_나온다(self):
        body = get(FakeSource()).body
        self.assertEqual(body["basis"], "시장 도매 기준가(참고)")
        self.assertEqual(body["agreed"]["unit_price_per_base_krw"], "2400.00")
        self.assertEqual(body["baseline"]["value"], "2400.00")
        self.assertEqual((body["assessment"]["verdict"], body["assessment"]["verdict_label"]), ("normal", "정상"))
        self.assertEqual((body["assessment"]["low"], body["assessment"]["high"]), ("2160.00", "2640.00"))
        self.assertIn("등급·산지·규격 차이", body["unknown"])
        self.assertEqual(body["market"]["status_label"], "읽음")
        self.assertEqual(body["market"]["fetched_at"], FETCHED.isoformat())

    def test_허용_오차_밖이면_경고이고_글자로도_알린다(self):
        body = get(FakeSource(agreed("30000"))).body  # 박스당 30,000원 = kg당 3,000원, 기준가 2,400원보다 25% 높다
        self.assertEqual((body["assessment"]["verdict"], body["assessment"]["verdict_label"]), ("warning", "경고"))
        self.assertEqual(body["assessment"]["deviation_pct"], "25.0")

    def test_허용_오차와_정확히_같으면_정상이다(self):
        self.assertEqual(get(FakeSource(agreed("26400"))).body["assessment"]["verdict"], "normal")

    def test_시세_단위를_기본_단위로_환산한다(self):
        # 20개 21,200원이고 20개 = 8kg이면 kg당 2,650원
        link = MarketLink("kamis", "245:00:04", "20개", Decimal(8))
        history = readings(["21200", "21200", "21200"], unit="20개")
        body = get(FakeSource(agreed("26500", "1", "10"), link=link, history=history)).body
        self.assertEqual(body["baseline"]["value"], "2650.00")

    def test_시세가_없으면_비교하지_않고_이유와_내용_없음을_보인다(self):
        body = get(FakeSource(history=[])).body
        self.assertIsNone(body["baseline"])
        self.assertIsNone(body["assessment"])
        self.assertEqual((body["market"]["status"], body["market"]["message"]), ("empty", "자료가 없습니다"))
        self.assertIn("시세 자료 없음", body["unknown"])

    def test_상품에_연결된_시세_품목이_없으면_그_이유를_적는다(self):
        body = get(FakeSource(link=None, history=[])).body
        self.assertIn("이 상품에 연결된 시세 품목이 없음", body["unknown"])
        self.assertIsNone(body["market"]["source"])

    def test_시세_단위가_연결의_단위와_다르면_비교하지_않는다(self):
        body = get(FakeSource(history=readings(["2400", "2400", "2400"], unit="포대"))).body
        self.assertIsNone(body["assessment"])
        self.assertTrue(any("단위 불일치" in u for u in body["unknown"]))

    def test_수집이_저장하는_원_접두어_단위도_연결의_단위와_같게_본다(self):
        # 실제 DB: 시세 줄은 "원/kg", 연결 표는 "kg". 예전에는 이 둘이 달라 모든 카드가 "단위 불일치"였다(2026-10-29, 실제 데이터로 확인)
        body = get(FakeSource(history=readings(["2400", "2400", "2400"], unit="원/kg"))).body
        self.assertEqual((body["baseline"]["value"], body["assessment"]["verdict"]), ("2400.00", "normal"))
        self.assertFalse(any("단위 불일치" in u for u in body["unknown"]))

    def test_대소문자_공백_호환_문자_차이는_같은_단위로_본다(self):
        for unit in ("KG", " kg ", "원/ KG", "㎏"):
            with self.subTest(unit=unit):
                body = get(FakeSource(history=readings(["2400", "2400", "2400"], unit=unit))).body
                self.assertFalse(any("단위 불일치" in u for u in body["unknown"]))

    def test_원_접두어를_빼도_다른_단위는_여전히_불일치다(self):
        body = get(FakeSource(history=readings(["2400", "2400", "2400"], unit="원/포대"))).body
        self.assertIsNone(body["assessment"])
        self.assertTrue(any("단위 불일치" in u for u in body["unknown"]))

    def test_허용_오차가_없으면_기준가만_보이고_판정하지_않는다(self):
        body = get(FakeSource(settings=CardSettings(None, 3, None))).body
        self.assertIsNotNone(body["baseline"])
        self.assertIsNone(body["assessment"])
        self.assertTrue(any("허용 오차 미설정" in u for u in body["unknown"]))

    def test_기준가_일수가_없으면_비교하지_않고_이유를_적는다(self):
        body = get(FakeSource(settings=CardSettings(Decimal(10), None, None))).body
        self.assertIsNone(body["baseline"])
        self.assertTrue(any("기준가 산정 일수 미설정" in u for u in body["unknown"]))

    def test_못_읽었으면_지난_값과_못_읽음을_함께_보인다(self):
        history = readings(["2400", "2400"]) + [StoredReading(
            MarketReading("kamis", "245:00:04", date(2026, 10, 28), ReadStatus.FAILED, None, "kg"), FETCHED + timedelta(hours=1))]
        body = get(FakeSource(history=history)).body
        self.assertEqual((body["market"]["status"], body["market"]["status_label"], body["market"]["message"]), ("failed", "못 읽음", "못 읽었습니다"))
        self.assertEqual(body["market"]["value"], "2400")
        self.assertIsNotNone(body["market"]["fetched_at"])

    def test_등록된_주문이_없으면_404(self):
        response = get(FakeSource(agreed_price=False))
        self.assertEqual(response.status, 404)
        self.assertIn("주문", response.body["error"])

    def test_수량이나_환산이_없어_기본_단위_단가를_못_만들면_422(self):
        for source in (FakeSource(agreed("24000", None)), FakeSource(agreed("24000", "3", "0")), FakeSource(agreed("0"))):
            with self.subTest():
                self.assertEqual(get(source).status, 422)


if __name__ == "__main__":
    unittest.main()
