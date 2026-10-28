import json
import unittest

from tests.test_entrypoints import UID, request
from vibecoding_project.adapters.supabase_rw import SupabaseRw
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.agreement import AgreementDependencies, save_agreement
from vibecoding_project.entrypoints.auth import AuthError, Caller
from vibecoding_project.entrypoints.http import dispatch

CUSTOMER, PRODUCT, MAIL, REQ = ("00000000-0000-4000-8000-00000000000%d" % n for n in (1, 2, 3, 4))
SAVED_ROW = {"id": "a-1", "customer_id": CUSTOMER, "product_id": PRODUCT, "kind": "unit_price", "value_number": 1400,
             "value_date": None, "unit": "kg", "currency": "KRW", "summary": "11월부터 인상 합의", "state": "current",
             "source_mail_id": MAIL, "request_id": REQ, "effective_from": "2026-11-01", "created_at": "2026-10-28T09:00:00+00:00"}
GOOD = {"customer_id": CUSTOMER, "product_id": PRODUCT, "kind": "unit_price", "value_number": "1400", "unit": "kg",
        "currency": "KRW", "summary": "11월부터 인상 합의", "effective_from": "2026-11-01", "source_mail_id": MAIL,
        "request_id": REQ, "evidence": {"source": "S2", "location": "본문 2문장"}}


class Db:
    """사용자 토큰으로 읽는 표와 DB 함수를 흉내 낸다. 부른 것을 기록한다."""

    def __init__(self, mail_rows=None, request_rows=None, rpc_reply=(200, SAVED_ROW)):
        self.mail_rows = [{"id": MAIL}] if mail_rows is None else mail_rows
        self.request_rows = [{"id": REQ}] if request_rows is None else request_rows
        self.rpc_reply, self.calls = rpc_reply, []

    def transport(self, method, url, headers, data):
        self.calls.append((method, url, json.loads(data) if data else None, dict(headers)))
        if "/rpc/record_agreement" in url:
            return self.rpc_reply
        if "/mail_messages" in url:
            return 200, self.mail_rows
        if "/requests" in url:
            return 200, self.request_rows
        raise AssertionError(url)

    def rpc_calls(self):
        return [c for c in self.calls if "/rpc/" in c[1]]


def deps(db: Db, role=Role.GENERAL):
    def authenticate(header):
        if header != "Bearer GOOD":
            raise AuthError(401, "로그인이 필요합니다")
        return Caller(UID, role, "GOOD")

    return AgreementDependencies(authenticate, lambda caller: SupabaseRw("https://x.supabase.co", "sb_publishable_T",
                                                                         user_jwt=caller.token, transport=db.transport))


def post(db, payload=None, role=Role.GENERAL, header="Bearer GOOD", method="POST", raw=None):
    body = raw if raw is not None else json.dumps(GOOD if payload is None else payload).encode()
    return dispatch(lambda r: save_agreement(r, deps(db, role)),
                    request(method, {"Authorization": header} if header else {}, body))


class SaveTest(unittest.TestCase):
    def test_general_user_saves_and_the_db_function_gets_text_numbers_and_the_users_token(self):
        db = Db()
        response = post(db)
        self.assertEqual(response.status, 200, response.body)
        self.assertEqual((response.body["agreement"]["id"], response.body["agreement"]["state"], response.body["agreement"]["kind"]),
                         ("a-1", "current", "unit_price"))
        (call,) = db.rpc_calls()
        self.assertEqual(call[3]["Authorization"], "Bearer GOOD")  # 사람의 권한으로 DB가 판단한다
        args = call[2]
        self.assertEqual((args["p_customer_id"], args["p_product_id"], args["p_kind"], args["p_value_number"], args["p_value_date"]),
                         (CUSTOMER, PRODUCT, "unit_price", "1400", None))
        self.assertEqual((args["p_source_mail_id"], args["p_request_id"], args["p_evidence"]),
                         (MAIL, REQ, {"source": "S2", "location": "본문 2문장"}))

    def test_agreement_without_a_product_and_with_a_date_only(self):
        payload = {**GOOD, "kind": "delivery_date", "product_id": None, "value_number": None, "value_date": "2026-11-30", "request_id": None}
        db = Db()
        self.assertEqual(post(db, payload).status, 200)
        args = db.rpc_calls()[0][2]
        self.assertEqual((args["p_product_id"], args["p_value_date"], args["p_request_id"]), (None, "2026-11-30", None))

    def test_other_kind_needs_only_a_summary(self):
        payload = {k: v for k, v in GOOD.items() if k not in ("value_number", "unit", "currency")} | {"kind": "other"}
        self.assertEqual(post(Db(), payload).status, 200)


class AccessTest(unittest.TestCase):
    def test_only_general_role_and_a_valid_token(self):
        for role in (Role.ADMIN, Role.MANAGEMENT):
            db = Db()
            self.assertEqual(post(db, role=role).status, 403)
            self.assertEqual(db.calls, [])
        self.assertEqual(post(Db(), header=None).status, 401)
        self.assertEqual(post(Db(), method="GET").status, 405)

    def test_a_mail_the_user_cannot_see_is_not_a_valid_source(self):
        db = Db(mail_rows=[])  # 다른 담당자의 메일은 DB의 행 단위 권한 때문에 보이지 않는다
        response = post(db)
        self.assertEqual(response.status, 404)
        self.assertIn("해결", response.body["error"])
        self.assertEqual(db.rpc_calls(), [])

    def test_a_request_that_does_not_belong_to_the_source_mail_is_refused(self):
        db = Db(request_rows=[])
        self.assertEqual(post(db).status, 422)
        self.assertEqual(db.rpc_calls(), [])


class ValidationTest(unittest.TestCase):
    def bad(self, **changes):
        payload = {**GOOD, **changes}
        db = Db()
        response = post(db, payload)
        self.assertEqual(response.status, 400, (changes, response.body))
        self.assertEqual(db.calls, [])
        return response

    def test_each_bad_value_is_a_400_before_anything_is_called(self):
        self.bad(summary="   ")
        self.bad(summary="가" * 301)
        self.bad(kind="discount")
        self.bad(value_number=1400)  # 숫자는 문자열로
        self.bad(value_number="많이")
        self.bad(value_number="-1")
        self.bad(value_number=None, value_date=None)  # 단가·수량·납기는 값이 있어야 한다
        self.bad(value_date="내일")
        self.bad(effective_from="2026/11/01")
        self.bad(evidence=["x"])
        self.bad(evidence={"source": "x" * 3000})
        self.bad(customer_id=None)
        self.bad(source_mail_id=None)

    def test_not_json_and_boundary_zero_value(self):
        self.assertEqual(post(Db(), raw=b"not json").status, 400)
        self.assertEqual(post(Db(), {**GOOD, "value_number": "0"}).status, 200)  # 경계값 0은 허용(test-data A6)


class DbErrorTest(unittest.TestCase):
    def reply(self, status, code, message):
        return post(Db(rpc_reply=(status, {"code": code, "message": message})))

    def test_db_refusals_become_clear_statuses(self):
        self.assertEqual(self.reply(403, "42501", "forbidden: 합의 사실은 담당자(일반)만 기록할 수 있습니다.").status, 403)
        self.assertEqual(self.reply(403, "42501", "forbidden: 본인의 접수 건에서만 합의 사실을 기록할 수 있습니다.").status, 403)
        self.assertEqual(self.reply(409, "23503", 'insert or update violates foreign key constraint').status, 422)
        self.assertEqual(self.reply(400, "23514", 'violates check constraint "agreement_has_value"').status, 422)

    def test_an_unknown_db_error_is_not_swallowed_and_not_leaked(self):
        response = self.reply(500, "XX000", "내부 문구 sb_secret_LEAK")
        self.assertEqual(response.status, 500)
        self.assertNotIn("LEAK", json.dumps(response.body))


if __name__ == "__main__":
    unittest.main()
