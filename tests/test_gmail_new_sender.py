"""+order 주소로 Gmail에 들어온 메일의 보낸 사람을 거래처로 등록해, 업로드(.eml)와 같은 흐름을 타게 한다."""
import json
import unittest
from dataclasses import replace
from itertools import count

from tests.test_gmail_job import NOW, FakeSource, message_id_of
from tests.test_workflow import CATALOG, NORMAL, OWNER, ROOT, ScriptedModel, World
from vibecoding_project.adapters.eml_parser import parse_eml
from vibecoding_project.adapters.gmail_job import poll_inbox
from vibecoding_project.adapters.supabase_catalog import add_customer
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.chat_rules import match_customer
from vibecoding_project.domain.request import AiStage
from vibecoding_project.domain.sender_customer import register_new_sender
from vibecoding_project.domain.workflow import handle_incoming_mail

NEW_SENDER = "owner@hansol-restaurant.example"


def raw(name="gmail_plus_order.eml"):
    return (ROOT / "mail" / name).read_bytes()


class Registry:
    def __init__(self):
        self.added = []

    def add(self, customer):
        self.added.append(customer)


def ids():
    numbers = count(1)
    return lambda: f"new-c{next(numbers)}"


class RegisterNewSenderTest(unittest.TestCase):
    def test_처음_보는_보낸_사람은_표시_이름으로_거래처가_된다(self):
        registry, ctx = Registry(), World().context(ScriptedModel(NORMAL))
        updated = register_new_sender(ctx, raw(), registry.add, ids())
        (customer,) = registry.added
        self.assertEqual((customer.name, customer.sender_addresses), ("한솔 레스토랑", (NEW_SENDER,)))
        self.assertIn(customer, updated.catalog.customers)  # 같은 수신 안의 다음 메일도 바로 식별된다

    def test_이미_등록된_보낸_사람은_다시_만들지_않는다(self):
        registry, ctx = Registry(), World().context(ScriptedModel(NORMAL))
        self.assertIs(register_new_sender(ctx, raw("flow_normal.eml"), registry.add, ids()), ctx)
        self.assertEqual(registry.added, [])

    def test_표시_이름이_없으면_주소를_이름으로_쓴다(self):
        mail = raw().replace("한솔 레스토랑 <owner@hansol-restaurant.example>".encode(), NEW_SENDER.encode())
        registry = Registry()
        register_new_sender(World().context(ScriptedModel(NORMAL)), mail, registry.add, ids())
        self.assertEqual(registry.added[0].name, NEW_SENDER)

    def test_대량_발송_메일은_거래처가_되지_않는다(self):
        mail = raw().replace(b"MIME-Version", b"Precedence: bulk\r\nMIME-Version")
        registry = Registry()
        register_new_sender(World().context(ScriptedModel(NORMAL)), mail, registry.add, ids())
        self.assertEqual(registry.added, [])

    def test_읽을_수_없는_메일은_그대로_넘겨_접수_단계가_오류를_알린다(self):
        registry, ctx = Registry(), World().context(ScriptedModel(NORMAL))
        self.assertIs(register_new_sender(ctx, b"not a mail", registry.add, ids()), ctx)
        self.assertEqual(registry.added, [])


class GmailPlusOrderFlowTest(unittest.TestCase):
    """업로드 때 가상식당 주소가 하던 일을, 처음 보는 Gmail 보낸 사람도 하게 되는지 끝까지 본다."""

    def poll(self, world, registry, model):
        cache = {"ctx": world.context(model)}

        def process(mail_raw, now, owner_id):
            cache["ctx"] = register_new_sender(cache["ctx"], mail_raw, registry.add, ids())
            return handle_incoming_mail(cache["ctx"], mail_raw, now=now, owner_id=owner_id)

        numbers = count(1)
        return poll_inbox(FakeSource(["gmail_plus_order.eml"]), world.requests, now=NOW,
                          new_id=lambda: f"req-{next(numbers)}", owner_id=OWNER, process=process)

    def test_처음_보는_보낸_사람의_주문도_거래처가_정해지고_추출됨이_된다(self):
        world, registry = World(), Registry()
        result = self.poll(world, registry, ScriptedModel(NORMAL))
        request = world.requests.find_by_message_id(message_id_of("gmail_plus_order.eml"))
        self.assertEqual((result.received, result.failed), (1, 0))
        self.assertEqual(request.ai_stage, AiStage.EXTRACTED)  # 거래처 미식별로 '확인 필요'에 멈추지 않는다
        self.assertEqual(len(registry.added), 1)


class ParseSenderNameTest(unittest.TestCase):
    def test_보낸_사람_표시_이름을_읽는다(self):
        self.assertEqual(parse_eml(raw()).sender_name, "한솔 레스토랑")

    def test_표시_이름이_없으면_빈_글자(self):
        mail = raw().replace("한솔 레스토랑 <owner@hansol-restaurant.example>".encode(), NEW_SENDER.encode())
        self.assertEqual(parse_eml(mail).sender_name, "")


class ChatFindsCustomerByAddressTest(unittest.TestCase):
    def test_메일_주소로_물어도_거래처를_찾는다(self):
        customer = replace(CATALOG.customers[0], sender_addresses=(NEW_SENDER,))
        match = match_customer(" Owner@Hansol-Restaurant.example ", (customer, *CATALOG.customers[1:]))
        self.assertEqual((match.status, match.customer.id), ("matched", customer.id))


class ChatUsesRequestSenderTest(unittest.TestCase):
    """접수 건 화면에서 챗봇을 열고 거래처 없이 물으면, 그 메일의 보낸 사람을 거래처로 쓴다."""

    def setUp(self):
        from tests import test_chat_graph as cg

        self.cg = cg
        self.question = "양파 지금 단가 얼마야?"
        self.no_customer = cg.classification(customer=None)
        self.sender = cg.CUSTOMER.sender_addresses[0]

    def chat(self, sender_of):
        from vibecoding_project.adapters.graphs.chat_graph import ChatGraph
        from vibecoding_project.adapters.memory_agreement_reader import MemoryAgreementReader

        classifier = self.cg.FakeClassifier({self.question: self.no_customer})
        return ChatGraph(classifier, MemoryAgreementReader([self.cg.fact("1400")]), self.cg.CATALOG, sender_of=sender_of)

    def test_접수_건의_보낸_사람으로_거래처를_정해_답한다(self):
        asked = []
        result = self.chat(lambda request_id: asked.append(request_id) or self.sender).ask(self.question, request_id="r-1")
        self.assertIn("1,400원", result.answer.text)
        self.assertEqual(asked, ["r-1"])

    def test_접수_건이_없으면_예전처럼_거래처를_되묻는다(self):
        result = self.chat(lambda request_id: self.sender).ask(self.question)
        self.assertIn("거래처", result.answer.text)
        self.assertNotIn("1,400원", result.answer.text)

    def test_질문에_거래처가_있으면_그것을_쓴다(self):
        classifier_answer = self.cg.classification()  # 질문에 가상식당이 적혀 있다
        from vibecoding_project.adapters.graphs.chat_graph import ChatGraph
        from vibecoding_project.adapters.memory_agreement_reader import MemoryAgreementReader

        asked = []
        chat = ChatGraph(self.cg.FakeClassifier({self.question: classifier_answer}),
                         MemoryAgreementReader([self.cg.fact("1400")]), self.cg.CATALOG,
                         sender_of=lambda request_id: asked.append(request_id) or "other@else.example")
        self.assertIn("1,400원", chat.ask(self.question, request_id="r-1").answer.text)
        self.assertEqual(asked, [])  # 접수 건을 읽을 필요가 없다


class Rows:
    def __init__(self):
        self.calls = []

    def __call__(self, method, url, headers, data):
        self.calls.append((method, url.split("/rest/v1/")[1].split("?")[0], json.loads(data) if data else None))
        return 201, []


class AddCustomerTest(unittest.TestCase):
    def test_거래처와_발신_주소를_한_줄씩_넣는다(self):
        fake = Rows()
        customer = replace(CATALOG.customers[0], id="new-c1", name="한솔 레스토랑", sender_addresses=(NEW_SENDER,), currency="KRW")
        add_customer(SupabaseRw("https://x.supabase.co", "service", transport=fake), customer)
        self.assertEqual([(m, t) for m, t, _ in fake.calls], [("POST", "customers"), ("POST", "customer_senders")])
        self.assertEqual(fake.calls[0][2], {"id": "new-c1", "name": "한솔 레스토랑", "currency": "KRW"})
        self.assertEqual(fake.calls[1][2], {"customer_id": "new-c1", "address": NEW_SENDER})


if __name__ == "__main__":
    unittest.main()
