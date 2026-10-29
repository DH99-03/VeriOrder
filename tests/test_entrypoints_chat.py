import json
import unittest

from tests.test_chat_graph import ASK_PRICE, CATALOG, FakeClassifier, classification, fact
from tests.test_entrypoints import UID, request
from vibecoding_project.adapters.graphs.chat_graph import ChatGraph
from vibecoding_project.adapters.memory_agreement_reader import MemoryAgreementReader
from vibecoding_project.domain.chat import ChatIntent, Classification
from vibecoding_project.domain.chat_ports import ClassifierUnavailableError
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.auth import AuthError, Caller
from vibecoding_project.entrypoints.chat import ChatDependencies, chat
from vibecoding_project.entrypoints.http import HttpError, dispatch


def deps(table=None, facts=(), role=Role.GENERAL, error=None, test_data=False, by_history=None):
    classifier = FakeClassifier(table or {}, error=error, by_history=by_history)

    def authenticate(header):
        if header != "Bearer GOOD":
            raise AuthError(401, "로그인이 필요합니다")
        return Caller(UID, role, "GOOD")

    built = []

    def graph_for(caller):
        built.append(caller)
        return ChatGraph(classifier, MemoryAgreementReader(list(facts)), CATALOG)

    return ChatDependencies(authenticate, graph_for, test_data), classifier, built


def post(d, payload, header="Bearer GOOD", method="POST", raw=None):
    body = raw if raw is not None else json.dumps(payload).encode()
    return dispatch(lambda r: chat(r, d), request(method, {"Authorization": header} if header else {}, body))


class AnswerTest(unittest.TestCase):
    def test_general_user_gets_the_stored_value_with_sources_and_the_contract_keys(self):
        d, _, built = deps({ASK_PRICE: classification()}, [fact("1400", mail="m-now")])
        response = post(d, {"question": ASK_PRICE})
        self.assertEqual(response.status, 200, response.body)
        body = response.body
        self.assertEqual(set(body), {"answer", "intent", "refused", "sources", "clarification", "test_data", "draft"})
        self.assertIn("1,400원", body["answer"])
        self.assertEqual((body["intent"], body["refused"], body["test_data"], body["clarification"]), ("current_value", False, False, None))
        self.assertEqual(body["sources"], [{"kind": "mail", "id": "m-now", "request_id": "r-1", "label": "합의 근거 메일"}])
        self.assertEqual([c.token for c in built], ["GOOD"])  # 그 사용자의 토큰으로 읽는 그래프를 만든다
        json.dumps(body)

    def test_test_data_mode_is_shown_in_the_answer(self):
        d, _, _ = deps({ASK_PRICE: classification()}, [fact()], test_data=True)
        self.assertTrue(post(d, {"question": ASK_PRICE}).body["test_data"])

    def test_orders_are_refused_with_a_normal_answer(self):
        d, _, _ = deps({"주문 등록해줘": Classification(ChatIntent.ACTION_REQUEST)}, [fact()])
        body = post(d, {"question": "주문 등록해줘"}).body
        self.assertEqual((body["refused"], body["intent"]), (True, "action_request"))

    def test_history_reaches_the_classifier(self):
        seen = []

        def by_history(question, history):
            seen.append([(t.role, t.text) for t in history])
            return Classification(ChatIntent.OUT_OF_SCOPE)

        d, _, _ = deps(by_history=by_history)
        post(d, {"question": "그럼 납기는?", "history": [{"role": "user", "text": ASK_PRICE}, {"role": "assistant", "text": "답"}]})
        self.assertEqual(seen, [[("user", ASK_PRICE), ("assistant", "답")]])


class AccessTest(unittest.TestCase):
    def test_only_general_role_with_a_valid_token_and_post(self):
        for role in (Role.ADMIN, Role.MANAGEMENT):
            d, classifier, built = deps(role=role)
            self.assertEqual(post(d, {"question": "q"}).status, 403)
            self.assertEqual((classifier.calls, built), ([], []))  # 모델도 부르지 않고 그래프도 만들지 않는다
        d, _, _ = deps()
        self.assertEqual(post(d, {"question": "q"}, header=None).status, 401)
        self.assertEqual(post(d, {"question": "q"}, method="GET").status, 405)


class BadInputTest(unittest.TestCase):
    def test_each_bad_request_is_400_and_the_model_is_not_called(self):
        d, classifier, _ = deps()
        history_ok = [{"role": "user", "text": "a"}]
        for payload in ({}, {"question": 5}, {"question": ""}, {"question": "   "}, {"question": "가" * 5000},
                        {"question": "q", "history": "x"}, {"question": "q", "history": ["x"]},
                        {"question": "q", "history": [{"role": "user"}]}, {"question": "q", "history": [{"role": "user", "text": 3}]},
                        {"question": "q", "history": history_ok * 41}):
            with self.subTest(str(payload)[:40]):
                response = post(d, payload)
                self.assertEqual(response.status, 400)
                self.assertIn("해결", response.body["error"])
        self.assertEqual(post(d, None, raw=b"not json").status, 400)
        self.assertEqual(classifier.calls, [])

    def test_boundary_history_of_forty_items_is_allowed(self):
        d, _, _ = deps({"q": Classification(ChatIntent.OUT_OF_SCOPE)})
        history = [{"role": "user" if i % 2 == 0 else "assistant", "text": str(i)} for i in range(40)]
        self.assertEqual(post(d, {"question": "q", "history": history}).status, 200)


class ModelFailureTest(unittest.TestCase):
    def test_model_failure_is_503_with_a_safe_notice(self):
        d, _, _ = deps(error=ClassifierUnavailableError("연결 실패"), facts=[fact()])
        response = post(d, {"question": ASK_PRICE})
        self.assertEqual(response.status, 503)
        self.assertIn("이해하지 못했습니다", response.body["error"])
        self.assertNotIn("1,400", json.dumps(response.body))

    def test_model_failure_with_an_order_is_still_a_refusal_not_an_error(self):
        d, _, _ = deps(error=ClassifierUnavailableError("연결 실패"))
        response = post(d, {"question": "주문 등록해줘"})
        self.assertEqual((response.status, response.body["refused"]), (200, True))

    def test_an_unexpected_error_is_a_generic_500(self):
        def boom(caller):
            raise RuntimeError("secret sb_secret_LEAK")

        d, _, _ = deps()
        broken = ChatDependencies(d.authenticate, boom)
        response = post(broken, {"question": "q"})
        self.assertEqual(response.status, 500)
        self.assertNotIn("LEAK", json.dumps(response.body))


class CompositionTest(unittest.TestCase):
    def test_missing_model_settings_are_named_without_values(self):
        from vibecoding_project.entrypoints.composition import chat_dependencies

        values = {"NEXT_PUBLIC_SUPABASE_URL": "https://x.supabase.co", "NEXT_PUBLIC_SUPABASE_ANON_KEY": "a",
                  "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_SHOULD_NOT_APPEAR"}
        with self.assertRaises(HttpError) as caught:
            chat_dependencies(values.get)
        self.assertEqual(caught.exception.status, 500)
        self.assertIn("LLM_API_KEY", caught.exception.message)
        self.assertIn("LLM_MODEL", caught.exception.message)
        self.assertNotIn("SHOULD_NOT_APPEAR", caught.exception.message)

    def test_complete_settings_build_dependencies_without_connecting(self):
        from vibecoding_project.entrypoints.composition import chat_dependencies

        values = {"NEXT_PUBLIC_SUPABASE_URL": "https://x.supabase.co", "NEXT_PUBLIC_SUPABASE_ANON_KEY": "a",
                  "SUPABASE_SERVICE_ROLE_KEY": "s", "LLM_API_KEY": "k", "LLM_MODEL": "m", "TEST_DATA_MODE": "1"}
        built = chat_dependencies(values.get)
        self.assertTrue(callable(built.authenticate) and built.test_data)


class DraftRequestTest(unittest.TestCase):
    def draft_deps(self):
        from tests.test_chat_draft import ASK, CUSTOMER, FakeDrafts, draft_classification

        drafts = FakeDrafts()
        classifier = FakeClassifier({ASK: draft_classification()})

        def authenticate(header):
            if header != "Bearer GOOD":
                raise AuthError(401, "로그인이 필요합니다")
            return Caller(UID, Role.GENERAL, "GOOD")

        return ChatDependencies(authenticate, lambda caller: ChatGraph(classifier, MemoryAgreementReader([]), CATALOG, drafts=drafts)), drafts, ASK

    def test_the_request_id_reaches_the_draft_service_and_the_response_carries_the_draft_text(self):
        d, drafts, ask = self.draft_deps()
        response = post(d, {"question": ask, "request_id": "r-1"})
        self.assertEqual(response.status, 200, response.body)
        self.assertEqual(response.body["intent"], "draft_request")
        self.assertEqual(response.body["sources"], [])
        self.assertEqual(response.body["draft"], {"request_id": "r-1", "subject": "[가상식당] 단가 확인 요청드립니다", "body": "단가를 확인해 주세요.", "problems": []})
        self.assertEqual([call[0] for call in drafts.calls], ["r-1"])

    def test_without_a_request_id_it_asks_back_and_a_non_text_request_id_is_a_400(self):
        d, drafts, ask = self.draft_deps()
        self.assertIsNotNone(post(d, {"question": ask}).body["clarification"])
        self.assertEqual(drafts.calls, [])
        self.assertEqual(post(d, {"question": ask, "request_id": 5}).status, 400)


if __name__ == "__main__":
    unittest.main()
