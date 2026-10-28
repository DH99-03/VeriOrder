import json
import unittest
from datetime import datetime, timezone
from itertools import count

from tests.test_entrypoints import UID, request
from tests.test_workflow import NORMAL, ROOT, ScriptedModel, World
from vibecoding_project.domain.request import RequestStatus
from vibecoding_project.domain.roles import Role
from vibecoding_project.domain.workflow import handle_incoming_mail
from vibecoding_project.entrypoints.auth import AuthError, Caller
from vibecoding_project.entrypoints.decide import DecideDependencies, decide
from vibecoding_project.entrypoints.http import dispatch
from vibecoding_project.entrypoints.register import RegisterDependencies, register

NOW = datetime(2026, 10, 28, 9, 0, tzinfo=timezone.utc)
S = RequestStatus
LINES = [{"product_id": "P001", "quantity": "3", "unit": "박스", "unit_price": "24000", "price_currency": "KRW"},
         {"product_id": "P002", "quantity": "40", "unit": "단", "unit_price": "2800", "price_currency": "KRW"}]
HEADER = {"po_number": "PO-FLOW-001", "ship_to": "가상시 가상구 샘플로 1", "desired_date": "2026-10-30", "currency": "KRW"}


def authenticate_as(role):
    def authenticate(header):
        if header != "Bearer GOOD":
            raise AuthError(401, "로그인이 필요합니다")
        return Caller(UID, role, "GOOD")

    return authenticate


class Setup:
    def __init__(self, role=Role.GENERAL, owner=UID):
        self.world = World()
        raw = (ROOT / "mail" / "flow_normal.eml").read_bytes()
        handle_incoming_mail(self.world.context(ScriptedModel(NORMAL)), raw, now=NOW, owner_id=owner)  # 접수 → req-1, 신청
        self.role, self.numbers = role, count(1)
        self.decide_deps = DecideDependencies(authenticate_as(role), self.world.requests, lambda caller: self.world.requests, lambda: NOW)
        self.register_deps = RegisterDependencies(
            authenticate_as(role), lambda: self.world.context(None), lambda: NOW,
            lambda: f"ord-{next(self.numbers)}", lambda: f"SO-{next(self.numbers):06d}")

    def post(self, handler, deps, payload, header="Bearer GOOD", method="POST", raw=None):
        body = raw if raw is not None else json.dumps(payload).encode()
        return dispatch(lambda r: handler(r, deps), request(method, {"Authorization": header} if header else {}, body))

    def decide(self, action="approve", reason=None, request_id="req-1", **options):
        payload = {"request_id": request_id, "action": action, **({"reason": reason} if reason else {})}
        return self.post(decide, self.decide_deps, payload, **options)

    def register(self, lines=None, request_id="req-1", extra=None, **options):
        payload = {"request_id": request_id, "customer_id": "C001", "header": HEADER, "lines": LINES if lines is None else lines, **(extra or {})}
        return self.post(register, self.register_deps, payload, **options)

    def status(self):
        return self.world.requests.get("req-1").status


class DecideTest(unittest.TestCase):
    def test_general_user_approves_and_the_history_names_that_user(self):
        s = Setup()
        response = s.decide("approve")
        self.assertEqual((response.status, response.body["request"]["status"], response.body["request"]["status_label"]), (200, "approved", "승인"))
        entry = s.world.requests.history("req-1")[-1]
        self.assertEqual((entry.actor_id, entry.actor_role, entry.to_status), (UID, Role.GENERAL, S.APPROVED))

    def test_reject_needs_a_reason_and_keeps_it(self):
        s = Setup()
        self.assertEqual(s.decide("reject").status, 400)
        self.assertEqual(s.status(), S.APPLIED)
        self.assertEqual(s.decide("reject", "수량이 맞지 않음").status, 200)
        self.assertEqual((s.status(), s.world.requests.history("req-1")[-1].note), (S.REJECTED, "수량이 맞지 않음"))

    def test_only_general_role_can_decide(self):
        for role in (Role.ADMIN, Role.MANAGEMENT):
            with self.subTest(role):
                s = Setup(role)
                self.assertEqual(s.decide("approve").status, 403)
                self.assertEqual(s.status(), S.APPLIED)

    def test_no_token_unknown_request_wrong_method_and_bad_input(self):
        s = Setup()
        self.assertEqual(s.decide(header=None).status, 401)
        self.assertEqual(s.decide(request_id="nope").status, 404)
        self.assertEqual(s.post(decide, s.decide_deps, {}, method="GET").status, 405)
        self.assertEqual(s.decide("explode").status, 400)
        self.assertEqual(s.post(decide, s.decide_deps, None, raw=b"not json").status, 400)
        self.assertEqual(s.post(decide, s.decide_deps, [1]).status, 400)
        self.assertEqual(s.status(), S.APPLIED)

    def test_a_closed_or_already_decided_request_is_a_conflict(self):
        s = Setup()
        s.decide("approve")
        again = s.decide("approve")
        self.assertEqual(again.status, 409)
        self.assertIn("해결", again.body["error"])
        s2 = Setup()
        s2.decide("reject", "사유")
        self.assertEqual(s2.decide("approve").status, 409)


class OtherOwnerTest(unittest.TestCase):
    """서버 키로 읽으므로 코드가 소유자를 직접 확인한다. 남의 요청은 없는 것처럼 404다."""

    def test_another_owners_request_cannot_be_decided_or_registered(self):
        s = Setup(owner="u-someone-else")
        self.assertEqual(s.decide("approve").status, 404)
        self.assertEqual(s.status(), S.APPLIED)
        self.world_approve(s)
        self.assertEqual(s.register().status, 404)
        self.assertEqual((s.status(), s.world.orders.all()), (S.APPROVED, []))

    @staticmethod
    def world_approve(s):  # 남의 요청이 승인된 상태를 직접 만든다(소유자 본인이 승인했다고 가정)
        from vibecoding_project.domain.request_flow import change_status
        from vibecoding_project.domain.roles import Actor
        change_status(s.world.requests, "req-1", S.APPROVED, actor=Actor("u-someone-else", Role.GENERAL), at=NOW)


class RegisterTest(unittest.TestCase):
    def test_approved_request_becomes_an_order_with_server_computed_values_and_is_done(self):
        s = Setup()
        s.decide("approve")
        response = s.register(extra={"base_quantity": "9999"})  # 화면이 보낸 환산값은 무시한다
        self.assertEqual(response.status, 200, response.body)
        order = response.body["order"]
        self.assertEqual((order["order_number"], response.body["request"]["status"], response.body["request"]["order_number"]), ("SO-000002", "done", "SO-000002"))
        self.assertEqual([i["base_quantity"] for i in order["items"]], ["60", "40"])
        self.assertEqual((order["items"][0]["unit_price_krw"], order["version"]), ("24000", 1))
        self.assertEqual(s.status(), S.COMPLETED)

    def test_registering_twice_gives_the_same_order(self):
        s = Setup()
        s.decide("approve")
        first, second = s.register(), s.register()
        self.assertEqual((second.status, second.body["order"]["order_id"]), (200, first.body["order"]["order_id"]))
        self.assertEqual(len(s.world.orders.all()), 1)

    def test_request_that_is_not_approved_is_a_conflict_and_nothing_is_saved(self):
        s = Setup()
        response = s.register()
        self.assertEqual(response.status, 409)
        self.assertEqual((s.status(), s.world.orders.all()), (S.APPLIED, []))

    def test_unknown_product_or_unconvertible_unit_is_422_and_the_request_stays_approved(self):
        for lines in ([{**LINES[0], "product_id": "NOPE"}], [{**LINES[0], "unit": "포대"}], [{**LINES[0], "unit": None}], []):
            with self.subTest(lines):
                s = Setup()
                s.decide("approve")
                response = s.register(lines=lines)
                self.assertEqual(response.status, 422)
                self.assertIn("해결", response.body["error"])
                self.assertEqual((s.status(), s.world.orders.all()), (S.APPROVED, []))

    def test_unknown_customer_fails_registration_and_the_reason_is_recorded(self):
        s = Setup()
        s.decide("approve")
        response = s.register(extra={"customer_id": "  "})
        self.assertEqual(response.status, 422)
        self.assertEqual((s.status(), s.world.requests.history("req-1")[-1].note != ""), (S.PROCESSING, True))

    def test_only_general_role_registers_and_bad_input_is_400(self):
        for role in (Role.ADMIN, Role.MANAGEMENT):
            s = Setup(role)
            self.assertEqual(s.register().status, 403)
        s = Setup()
        s.decide("approve")
        for bad in ([{**LINES[0], "quantity": "많이"}], [{**LINES[0], "quantity": 3.5}], ["x"], "x"):
            with self.subTest(bad):
                self.assertEqual(s.register(lines=bad).status, 400)
        self.assertEqual(s.post(register, s.register_deps, {"request_id": "req-1", "customer_id": "C001", "header": {**HEADER, "desired_date": "내일"}, "lines": LINES}).status, 400)
        self.assertEqual(s.register(header=None).status, 401)
        self.assertEqual(s.register(request_id="nope").status, 404)


if __name__ == "__main__":
    unittest.main()
