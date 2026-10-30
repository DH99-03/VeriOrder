import unittest
from datetime import datetime, timezone

from vibecoding_project.adapters.supabase_mail_connections import MailConnection, SupabaseMailConnections

NOW = datetime(2026, 10, 28, 9, 30, tzinfo=timezone.utc)


class FakeRest:
    def __init__(self, answer=None):
        self.calls, self.answer = [], answer

    def select(self, table, **params):
        self.calls.append((table, dict(params)))
        return self.answer

    def rpc(self, name, args):
        self.calls.append((name, dict(args)))
        return self.answer


class SupabaseMailConnectionsTest(unittest.TestCase):
    def test_저장은_DB_함수에_회원_주소_열쇠를_넘기고_연결_id를_돌려준다(self):
        rest = FakeRest("conn-1")
        self.assertEqual(SupabaseMailConnections(rest).save("u-1", "demo@x.test", "R"), "conn-1")
        self.assertEqual(rest.calls, [("save_mail_connection", {"p_profile_id": "u-1", "p_account_email": "demo@x.test", "p_refresh_token": "R"})])

    def test_읽을_연결_목록을_값_객체로_바꾼다(self):
        rows = [{"connection_id": "c-1", "profile_id": "u-1", "account_email": "demo@x.test", "refresh_token": "R"}]
        self.assertEqual(SupabaseMailConnections(FakeRest(rows)).pollable(), [MailConnection("c-1", "u-1", "demo@x.test", "R")])

    def test_목록이_비었거나_목록이_아니면_빈_목록이다(self):
        for answer in (None, [], {}):
            self.assertEqual(SupabaseMailConnections(FakeRest(answer)).pollable(), [])

    def test_보낼_Gmail은_그_사용자의_연결만_돌려주고_없으면_None이다(self):
        rows = [{"connection_id": "c-1", "profile_id": "u-1", "account_email": "a@x.test", "refresh_token": "R1"},
                {"connection_id": "c-2", "profile_id": "u-2", "account_email": "b@x.test", "refresh_token": "R2"}]
        connections = SupabaseMailConnections(FakeRest(rows))
        self.assertEqual(connections.for_profile("u-2"), MailConnection("c-2", "u-2", "b@x.test", "R2"))
        self.assertIsNone(connections.for_profile("u-9"))
        self.assertIsNone(SupabaseMailConnections(FakeRest(None)).for_profile("u-1"))

    def test_그_Gmail을_지금_연결한_회원을_주소를_소문자로_맞춰_묻고_없으면_None이다(self):
        rest = FakeRest([{"profile_id": "u-7"}])
        self.assertEqual(SupabaseMailConnections(rest).connected_owner("  Demo@X.test "), "u-7")
        table, params = rest.calls[0]
        self.assertEqual((table, params["account_email"], params["status"]), ("mail_connections", "eq.demo@x.test", "eq.connected"))
        self.assertIsNone(SupabaseMailConnections(FakeRest([])).connected_owner("none@x.test"))

    def test_상태_표시는_연결_id와_상태와_시각을_넘긴다(self):
        rest = FakeRest()
        SupabaseMailConnections(rest).mark("c-1", status="expired", checked_at=NOW)
        self.assertEqual(rest.calls, [("mark_mail_connection", {"p_connection_id": "c-1", "p_status": "expired", "p_checked_at": NOW.isoformat()})])


if __name__ == "__main__":
    unittest.main()
