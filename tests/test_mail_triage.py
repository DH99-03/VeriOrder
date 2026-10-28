import unittest
from datetime import datetime, timezone
from itertools import count
from pathlib import Path

from vibecoding_project.adapters.catalog_json import load_catalog
from vibecoding_project.adapters.eml_parser import parse_eml
from vibecoding_project.adapters.gmail_job import poll_inbox
from vibecoding_project.adapters.gmail_source import MessageRef
from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository
from vibecoding_project.domain.catalog import Customer
from vibecoding_project.domain.intake import receive_mail
from vibecoding_project.domain.mail import ParsedMail
from vibecoding_project.domain.mail_triage import (
    AD_OR_AUTOMATED,
    HAS_LINK,
    PERSONAL_INFO,
    MailRejected,
    reject_reasons,
    trusted_senders,
)

NOW = datetime(2026, 10, 28, 9, 30, tzinfo=timezone.utc)
MAIL_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "mail"


def mail(body="양파 50kg 2박스 부탁드립니다", subject="주문 드립니다", sender="buyer@sample-restaurant.example", bulk=False):
    return ParsedMail("m@x", sender, subject, body, None, (), is_bulk=bulk)


def raw(body, *, subject="주문 드립니다", sender="buyer@sample-restaurant.example", headers="", message_id="t1@x", content_type="text/plain"):
    return (f"From: {sender}\nMessage-ID: <{message_id}>\nSubject: {subject}\n{headers}MIME-Version: 1.0\n"
            f"Content-Type: {content_type}; charset=UTF-8\n\n{body}\n").encode()


CATALOG_DIR = MAIL_DIR.parent / "catalog"
REGISTERED = trusted_senders(load_catalog(CATALOG_DIR / "products.json", CATALOG_DIR / "customers.json").customers)
SIGNED = frozenset({"buyer@sample-restaurant.example"})  # 이 시험이 등록 거래처로 정한 보낸 사람


class NormalMailsPassTest(unittest.TestCase):
    def test_가상_시험_메일은_모두_통과한다(self):
        # 서명에 홈페이지가 있는 메일(signature_link_order.eml)은 등록 거래처가 보냈을 때만 통과한다. 실제 가상 거래처 목록으로 본다
        for path in MAIL_DIR.glob("*.eml"):
            if path.name.startswith("broken_"):
                continue
            with self.subTest(path.name):
                self.assertEqual(reject_reasons(parse_eml(path.read_bytes()), REGISTERED), ())

    def test_전화번호_이메일_주소_일반_숫자는_개인정보로_보지_않는다(self):
        body = "담당 홍길동 010-1234-5678, buyer@sample-restaurant.example, 서울시 가상구 1번지, 주문번호 2026-06-0001, 합계 1,250,000원"
        self.assertEqual(reject_reasons(mail(body)), ())


class AdOrAutomatedTest(unittest.TestCase):
    def test_대량_발송_표시가_있으면_제외한다(self):
        self.assertEqual(reject_reasons(mail(bulk=True)), (AD_OR_AUTOMATED,))

    def test_제목에_광고_표시가_있으면_제외한다(self):
        for subject in ("(광고) 특가 안내", "[광고] 신제품", " (광고)할인"):
            with self.subTest(subject):
                self.assertEqual(reject_reasons(mail(subject=subject)), (AD_OR_AUTOMATED,))

    def test_자동_발송_주소는_제외한다(self):
        for sender in ("noreply@x.example", "no-reply@x.example", "mailer-daemon@x.example"):
            with self.subTest(sender):
                self.assertEqual(reject_reasons(mail(sender=sender)), (AD_OR_AUTOMATED,))

    def test_제목_중간의_광고라는_말은_제외하지_않는다(self):
        self.assertEqual(reject_reasons(mail(subject="광고 매체 주문 건 문의")), ())


class LinkTest(unittest.TestCase):
    def test_http_https_www_링크가_있으면_제외한다(self):
        for body in ("확인 https://example.test/a", "http://example.test", "WWW.example.test 참고"):
            with self.subTest(body):
                self.assertEqual(reject_reasons(mail(body)), (HAS_LINK,))

    def test_mailto와_링크_없는_주소_글자는_제외하지_않는다(self):
        self.assertEqual(reject_reasons(mail("문의 mailto:buyer@sample-restaurant.example")), ())

    def test_제목의_링크도_본다(self):
        self.assertEqual(reject_reasons(mail(subject="확인 http://example.test")), (HAS_LINK,))


def signed(body, *, sender="buyer@sample-restaurant.example", trusted=SIGNED):
    return reject_reasons(mail(body, sender=sender), trusted)


class OwnSiteLinkTest(unittest.TestCase):
    """등록 거래처가 서명에 자기 홈페이지를 넣은 정상 주문은 통과하고, 그 밖의 링크는 계속 제외한다."""

    def test_등록_거래처_서명의_자기_홈페이지는_통과한다(self):
        for body in (
            "감사합니다.\nhttps://www.sample-restaurant.example",
            "홈페이지 www.sample-restaurant.example.",
            "(https://shop.sample-restaurant.example/about?x=1)",
            "HTTPS://WWW.SAMPLE-RESTAURANT.EXAMPLE:8080/a",
            "http://sample-restaurant.example/",
        ):
            with self.subTest(body):
                self.assertEqual(signed(body), ())

    def test_signature_link_order_메일은_등록_거래처가_보냈을_때만_통과한다(self):
        mail_ = parse_eml((MAIL_DIR / "signature_link_order.eml").read_bytes())
        self.assertEqual(reject_reasons(mail_, REGISTERED), ())
        self.assertEqual(reject_reasons(mail_), (HAS_LINK,))

    def test_모르는_보낸_사람은_자기_도메인_링크도_제외한다(self):
        # 피싱은 가짜 도메인으로 보내고 같은 도메인으로 링크를 건다
        self.assertEqual(signed("https://www.sample-restaurant.example", trusted=frozenset()), (HAS_LINK,))
        self.assertEqual(signed("https://www.sample-restaurant.example", sender="other@sample-restaurant.example"), (HAS_LINK,))

    def test_등록_거래처라도_다른_사이트_링크는_제외한다(self):
        for body in ("https://evil.test/login", "서명 www.sample-restaurant.example 그리고 https://evil.test", "http://203.0.113.9/a"):
            with self.subTest(body):
                self.assertEqual(signed(body), (HAS_LINK,))

    def test_비슷한_도메인_속임수는_제외한다(self):
        for body in (
            "https://sample-restaurant.example.evil.test",
            "https://evil-sample-restaurant.example",
            "https://sample-restaurant.example@evil.test/",
            "https://evil.test\\@sample-restaurant.example",
            "https://www.sample-restaurant.example:pw@evil.test/login",  # 사용자:비밀번호@호스트 꼴로 회사 도메인을 앞에 둠
            "https://sample-restaurant.example%40evil.test",
            "https://[::1]/a",
        ):
            with self.subTest(body):
                self.assertEqual(signed(body), (HAS_LINK,))

    def test_co_kr_같은_2단계_도메인도_회사_단위로_본다(self):
        trusted = frozenset({"buy@mail.gasang.co.kr"})
        self.assertEqual(signed("https://www.gasang.co.kr", sender="buy@mail.gasang.co.kr", trusted=trusted), ())
        self.assertEqual(signed("https://www.other.co.kr", sender="buy@mail.gasang.co.kr", trusted=trusted), (HAS_LINK,))
        self.assertEqual(signed("https://co.kr", sender="buy@mail.gasang.co.kr", trusted=trusted), (HAS_LINK,))

    def test_누구나_쓰는_무료_메일은_등록돼_있어도_자기_사이트를_인정하지_않는다(self):
        trusted = frozenset({"cust@naver.com", "cust@gmail.com"})
        self.assertEqual(signed("https://blog.naver.com/someone", sender="cust@naver.com", trusted=trusted), (HAS_LINK,))
        self.assertEqual(signed("https://www.gmail.com", sender="cust@gmail.com", trusted=trusted), (HAS_LINK,))

    def test_HTML_링크는_눈에_보이는_글자가_아니라_실제_주소로_판단한다(self):
        own = '<p>감사합니다 <a href="https://www.sample-restaurant.example/">홈페이지</a></p>'
        disguised = '<p><a href="https://evil.test/x">www.sample-restaurant.example</a></p>'
        self.assertEqual(reject_reasons(parse_eml(raw(own, content_type="text/html")), SIGNED), ())
        self.assertEqual(reject_reasons(parse_eml(raw(disguised, content_type="text/html")), SIGNED), (HAS_LINK,))

    def test_링크_말고_다른_제외_이유는_등록_거래처여도_그대로_적용한다(self):
        self.assertEqual(signed("https://www.sample-restaurant.example 인증번호 123456"), (PERSONAL_INFO,))
        self.assertEqual(reject_reasons(mail("https://www.sample-restaurant.example", bulk=True), SIGNED), (AD_OR_AUTOMATED,))

    def test_신뢰_목록은_거래처_발신_주소를_정규화해서_만든다(self):
        customers = [Customer("C1", "가", (), (" Order@Gasang.Example ", "b@x.example"), "KRW"), Customer("C2", "나", (), (), "KRW")]
        self.assertEqual(trusted_senders(customers), frozenset({"order@gasang.example", "b@x.example"}))
        self.assertEqual(signed("https://gasang.example", sender="ORDER@gasang.example", trusted=trusted_senders(customers)), ())

    def test_거절_안내에_거래처_주소_등록_방법이_나온다(self):
        self.assertIn("발신 주소를 회사 설정에 등록", str(MailRejected((HAS_LINK,))))


class PersonalInfoTest(unittest.TestCase):
    def test_주민등록번호_모양을_제외한다(self):
        for body in ("번호 900101-1234567", "9001011234567", "900101 2345678"):
            with self.subTest(body):
                self.assertEqual(reject_reasons(mail(body)), (PERSONAL_INFO,))

    def test_카드번호는_검증_숫자가_맞을_때만_제외한다(self):
        self.assertEqual(reject_reasons(mail("카드 4111 1111 1111 1111")), (PERSONAL_INFO,))
        self.assertEqual(reject_reasons(mail("카드 4111-1111-1111-1111")), (PERSONAL_INFO,))
        self.assertEqual(reject_reasons(mail("번호 4111 1111 1111 1112")), ())

    def test_비밀번호와_인증_알림_단어를_제외한다(self):
        for body in ("비밀번호를 알려 드립니다", "인증번호 123456", "Your verification code is 1", "OTP 입력", "보안 알림입니다", "2단계 인증 사용 설정됨"):
            with self.subTest(body):
                self.assertEqual(reject_reasons(mail(body)), (PERSONAL_INFO,))

    def test_이유는_여러_개가_함께_나온다(self):
        self.assertEqual(reject_reasons(mail("https://x.test 비밀번호", bulk=True)), (AD_OR_AUTOMATED, HAS_LINK, PERSONAL_INFO))

    def test_같은_메일이면_같은_결과다(self):
        one = mail("인증번호 https://x.test")
        self.assertEqual(reject_reasons(one), reject_reasons(one))


class ParserSignalsTest(unittest.TestCase):
    def test_머리글로_대량_자동_스팸_발송을_알아본다(self):
        for header in ("List-Unsubscribe: <mailto:u@x>\n", "List-Id: <l.x>\n", "Precedence: bulk\n", "Auto-Submitted: auto-generated\n",
                       "X-Spam-Flag: YES\n", "X-Spam-Status: Yes, score=9\n"):
            with self.subTest(header):
                self.assertTrue(parse_eml(raw("본문", headers=header)).is_bulk)

    def test_일반_메일과_자동_회신이_아님_표시는_대량이_아니다(self):
        for header in ("", "Auto-Submitted: no\n", "X-Spam-Status: No, score=0.1\n", "Precedence: first-class\n"):
            with self.subTest(header):
                self.assertFalse(parse_eml(raw("본문", headers=header)).is_bulk)

    def test_글자에_주소가_없어도_HTML_링크는_본문에_드러난다(self):
        html = '<p>주문은 <a href="https://example.test/o?id=1">여기</a>, 문의 <a href="mailto:a@x.test">메일</a></p>'
        body = parse_eml(raw(html, content_type="text/html")).body_text
        self.assertIn("https://example.test/o?id=1", body)
        self.assertNotIn("mailto", body)
        self.assertEqual(reject_reasons(parse_eml(raw(html, content_type="text/html"))), (HAS_LINK,))


class IntakeRejectsTest(unittest.TestCase):
    def receive(self, data, repo):
        return receive_mail(data, repo, now=NOW, new_id=lambda: "req-1", parse=parse_eml, owner_id="u-1")

    def test_제외_대상은_저장하지_않고_이유를_알린다(self):
        repo = MemoryRequestRepository()
        with self.assertRaises(MailRejected) as caught:
            self.receive(raw("인증번호 123456 https://x.test"), repo)
        self.assertEqual(caught.exception.reasons, (HAS_LINK, PERSONAL_INFO))
        self.assertIn("원인", str(caught.exception))
        self.assertIn("해결", str(caught.exception))
        self.assertNotIn("123456", str(caught.exception))  # 메일 내용은 오류에 넣지 않는다
        self.assertIsNone(repo.find_by_message_id("t1@x"))

    def test_이미_접수된_메일은_다시_걸러내지_않고_중복으로_돌려준다(self):
        repo = MemoryRequestRepository()
        self.receive(raw("양파 50kg"), repo)
        again = self.receive(raw("양파 50kg"), repo)
        self.assertTrue(again.duplicate)


class FakeSource:
    def __init__(self, mails):
        self.mails = mails

    def recent_refs(self, limit=25):
        return [MessageRef(f"g{i}", f"id{i}@x") for i in range(len(self.mails))]

    def fetch_raw(self, gmail_id):
        return self.mails[int(gmail_id[1:])]


class PollSkipsTest(unittest.TestCase):
    def poll(self, mails, repo):
        numbers = count(1)
        return poll_inbox(FakeSource(mails), repo, now=NOW, new_id=lambda: f"req-{next(numbers)}", owner_id="u-1")

    def test_제외한_메일은_접수하지_않고_세어서_이유를_알린다(self):
        repo = MemoryRequestRepository()
        result = self.poll([raw("양파 50kg", message_id="id0@x"), raw("https://x.test", message_id="id1@x"),
                            raw("본문", headers="List-Unsubscribe: <mailto:u@x>\n", message_id="id2@x")], repo)
        self.assertEqual((result.status, result.received, result.skipped, result.failed), ("read", 1, 2, 0))
        self.assertIn("제외 2통", result.message)
        self.assertIn(HAS_LINK, result.message)
        self.assertIsNotNone(repo.find_by_message_id("id0@x"))
        self.assertIsNone(repo.find_by_message_id("id1@x"))
        self.assertIsNone(repo.find_by_message_id("id2@x"))
        self.assertEqual(result.as_dict()["skipped"], 2)

    def test_등록_거래처의_서명_홈페이지_메일은_신뢰_목록이_있을_때만_접수한다(self):
        signed_mail = raw("주문 50kg\nwww.sample-restaurant.example", message_id="id0@x")
        repo = MemoryRequestRepository()
        strict = poll_inbox(FakeSource([signed_mail]), repo, now=NOW, new_id=lambda: "req-1", owner_id="u-1")
        self.assertEqual((strict.received, strict.skipped), (0, 1))
        trusted = poll_inbox(FakeSource([signed_mail]), repo, now=NOW, new_id=lambda: "req-2", owner_id="u-1",
                             trusted_senders=SIGNED)
        self.assertEqual((trusted.received, trusted.skipped), (1, 0))
        self.assertIsNotNone(repo.find_by_message_id("id0@x"))

    def test_모두_제외되면_접수_0건이고_실패가_아니다(self):
        result = self.poll([raw("https://x.test", message_id="id0@x")], MemoryRequestRepository())
        self.assertEqual((result.status, result.received, result.skipped, result.failed), ("empty", 0, 1, 0))


if __name__ == "__main__":
    unittest.main()
