import unittest
from datetime import datetime, timezone
from pathlib import Path

from vibecoding_project.adapters.gmail_poll_all import LABELED_QUERY, run_poll_all
from vibecoding_project.adapters.gmail_source import GmailAuthError, GmailError, MessageRef
from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository
from vibecoding_project.adapters.supabase_mail_connections import MailConnection, SupabaseMailConnections
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.domain.workflow import WorkflowResult

MAIL_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "mail"
NOW = datetime(2026, 10, 28, 9, 30, tzinfo=timezone.utc)
BASE = {"GOOGLE_OAUTH_CLIENT_ID": "web-id", "GOOGLE_OAUTH_CLIENT_SECRET": "web-secret"}


def message_id_of(name):
    for line in (MAIL_DIR / name).read_text(encoding="utf-8").splitlines():
        if line.lower().startswith("message-id:"):
            return line.split(":", 1)[1].strip().strip("<>")
    raise AssertionError(name)


class FakeSource:
    """열쇠(refresh_token)마다 받은편지함이 따로 있는 가짜 Gmail. 읽을 때 쓴 검색어를 남긴다."""

    queries = []

    def __init__(self, credentials, inboxes):
        self.token, self.inboxes = credentials.refresh_token, inboxes

    def recent_refs(self, limit=25, query="default"):
        FakeSource.queries.append((self.token, query))
        inbox = self.inboxes[self.token]
        if isinstance(inbox, Exception):
            raise inbox
        return [MessageRef(f"g-{name}", message_id_of(name)) for name in inbox]

    def fetch_raw(self, gmail_id):
        return (MAIL_DIR / gmail_id.removeprefix("g-")).read_bytes()


class FakeConnections(SupabaseMailConnections):
    def __init__(self, rows):
        self.rows, self.marks = rows, []

    def pollable(self):
        return self.rows

    def mark(self, connection_id, *, status, checked_at):
        self.marks.append((connection_id, status))


def poll(inboxes, rows, setting=None, repo=None):
    FakeSource.queries = []
    connections = FakeConnections(rows)
    repo = MemoryRequestRepository() if repo is None else repo
    result = run_poll_all({**BASE, **(setting or {})}.get, repo=repo, connections=connections, now=NOW,
                          source_factory=lambda credentials: FakeSource(credentials, inboxes))
    return result, repo, connections


def poll_signed(trusted):
    FakeSource.queries = []
    repo = MemoryRequestRepository()
    result = run_poll_all(BASE.get, repo=repo, connections=FakeConnections([connection("T1", "user-1")]), now=NOW,
                          source_factory=lambda credentials: FakeSource(credentials, {"T1": ["signature_link_order.eml"]}),
                          trusted_senders=trusted)
    return result, repo


def connection(token, owner, cid=None):
    return MailConnection(cid or f"c-{token}", owner, f"{owner}@x.test", token)


class ProcessPassThroughTest(unittest.TestCase):
    def test_연결된_메일함과_환경변수_메일함_모두_받은_메일을_넘겨받은_처리_단계로_보낸다(self):
        calls = []

        def process(raw, now, owner_id):
            calls.append((owner_id, raw[:12]))
            return WorkflowResult(None, False, "", None, None, (), (), None, None, ())  # 호출 여부만 보는 가짜 결과

        FakeSource.queries = []
        run_poll_all({**BASE, "GMAIL_REFRESH_TOKEN": "ENV", "GMAIL_OWNER_PROFILE_ID": "u-env", "GMAIL_CLIENT_ID": "i", "GMAIL_CLIENT_SECRET": "s"}.get,
                     repo=MemoryRequestRepository(), connections=FakeConnections([connection("T1", "user-1")]), now=NOW, process=process,
                     source_factory=lambda credentials: FakeSource(credentials, {"T1": ["flow_normal.eml"], "ENV": ["flow_missing.eml"]}))
        self.assertEqual(sorted(owner for owner, _ in calls), ["u-env", "user-1"])

    def test_처리_단계가_없으면_예전처럼_접수만_한다(self):
        result, repo, _ = poll({"T1": ["order_normal.eml"]}, [connection("T1", "user-1")])
        self.assertEqual(result.received, 1)
        self.assertEqual(repo.find_by_message_id(message_id_of("order_normal.eml")).ai_stage.value, "classified")


class RunPollAllTest(unittest.TestCase):
    def test_연결마다_그_사람의_접수함으로_접수하고_라벨_검색어로만_읽는다(self):
        result, repo, connections = poll({"T1": ["order_normal.eml"], "T2": ["flow_normal.eml"]},
                                         [connection("T1", "user-1"), connection("T2", "user-2")])
        self.assertEqual((result.status, result.received), ("read", 2))
        self.assertEqual(repo.find_by_message_id(message_id_of("order_normal.eml")).owner_id, "user-1")
        self.assertEqual(repo.find_by_message_id(message_id_of("flow_normal.eml")).owner_id, "user-2")
        self.assertEqual(FakeSource.queries, [("T1", LABELED_QUERY), ("T2", LABELED_QUERY)])
        self.assertEqual(connections.marks, [("c-T1", "connected"), ("c-T2", "connected")])

    def test_신뢰_목록을_수신_작업이_메일_거르기까지_넘긴다(self):
        # 서명에 자기 홈페이지가 있는 등록 거래처 메일: 신뢰 목록이 있으면 접수, 없으면 링크 때문에 제외
        accepted, repo = poll_signed(frozenset({"order@gasang-sikdang.example"}))
        self.assertEqual((accepted.received, accepted.skipped), (1, 0))
        self.assertIsNotNone(repo.find_by_message_id(message_id_of("signature_link_order.eml")))
        refused, repo = poll_signed(frozenset())
        self.assertEqual((refused.received, refused.skipped), (0, 1))
        self.assertIsNone(repo.find_by_message_id(message_id_of("signature_link_order.eml")))

    def test_구글이_열쇠를_거부한_연결만_만료로_표시하고_나머지는_계속_읽는다(self):
        result, repo, connections = poll({"T1": GmailAuthError("거부"), "T2": ["order_normal.eml"]},
                                         [connection("T1", "user-1"), connection("T2", "user-2")])
        self.assertEqual((result.status, result.received), ("read", 1))
        self.assertEqual(connections.marks, [("c-T1", "expired"), ("c-T2", "connected")])
        self.assertIn("읽지 못한 메일함 1개", result.message)

    def test_한_메일함의_DB_거부가_다른_메일함_수신을_멈추지_않는다(self):
        # 2026-10-29 운영: 연결을 만든 뒤 수신이 매번 500으로 끝나 시연용 메일함까지 멈췄다
        result, repo, connections = poll({"T1": SupabaseError(500, "XX000", "invalid_input: 형식"), "T2": ["order_normal.eml"]},
                                         [connection("T1", "user-1"), connection("T2", "user-2")])
        self.assertEqual((result.status, result.received), ("read", 1))
        self.assertIsNotNone(repo.find_by_message_id(message_id_of("order_normal.eml")))
        self.assertEqual(connections.marks, [("c-T2", "connected")])
        text = " ".join(result.problems)
        self.assertIn("상태 500", text)
        self.assertIn("코드 XX000", text)
        self.assertIn("invalid_input", text)

    def test_예기치_못한_오류는_종류만_남기고_원인_문구의_비밀은_싣지_않는다(self):
        result, _, _ = poll({"T1": ValueError("Bearer sk-secret-123")}, [connection("T1", "user-1")])
        self.assertEqual(result.status, "failed")
        text = " ".join(result.problems)
        self.assertIn("ValueError", text)
        self.assertNotIn("sk-secret", text)

    def test_일시_오류는_만료로_표시하지_않는다(self):
        result, _, connections = poll({"T1": GmailError("잠시 뒤 다시")}, [connection("T1", "user-1")])
        self.assertEqual(result.status, "failed")
        self.assertEqual(connections.marks, [("c-T1", "connected")])

    def test_모든_메일함을_못_읽으면_못_읽음이고_새_메일이_없으면_없음이다(self):
        failed, _, _ = poll({"T1": GmailError("x")}, [connection("T1", "user-1")])
        empty, _, _ = poll({"T1": []}, [connection("T1", "user-1")])
        self.assertEqual((failed.status, empty.status), ("failed", "empty"))
        self.assertIn("새 메일이 없습니다", empty.message)

    def test_연결도_환경변수_메일함도_없으면_없다고_알린다(self):
        result, _, _ = poll({}, [])
        self.assertEqual((result.status, result.message), ("empty", "연결된 메일함이 없습니다."))

    def test_환경변수_메일함도_함께_읽고_라벨_검색어로만_읽는다(self):
        # 시연용이어도 실제 계정이라 라벨 없이 받은편지함 전체를 읽으면 개인 메일이 접수된다
        env = {"GMAIL_CLIENT_ID": "d-id", "GMAIL_CLIENT_SECRET": "d-secret", "GMAIL_REFRESH_TOKEN": "ENV", "GMAIL_OWNER_PROFILE_ID": "demo-owner"}
        result, repo, _ = poll({"T1": ["order_normal.eml"], "ENV": ["flow_normal.eml"]}, [connection("T1", "user-1")], env)
        self.assertEqual(result.received, 2)
        self.assertEqual(repo.find_by_message_id(message_id_of("flow_normal.eml")).owner_id, "demo-owner")
        self.assertEqual(FakeSource.queries[1], ("ENV", LABELED_QUERY))

    def test_환경변수_메일함에_담당자가_없으면_그_메일함만_못_읽음이다(self):
        env = {"GMAIL_CLIENT_ID": "i", "GMAIL_CLIENT_SECRET": "s", "GMAIL_REFRESH_TOKEN": "ENV"}
        result, _, _ = poll({"T1": ["order_normal.eml"]}, [connection("T1", "user-1")], env)
        self.assertEqual((result.status, result.received), ("read", 1))
        self.assertTrue(any("GMAIL_OWNER_PROFILE_ID" in problem for problem in result.problems))

    def test_웹_클라이언트_설정이_없으면_읽지_않고_이름만_알린다(self):
        FakeSource.queries = []
        connections = FakeConnections([connection("T1", "user-1")])
        result = run_poll_all({}.get, repo=MemoryRequestRepository(), connections=connections, now=NOW,
                              source_factory=lambda credentials: FakeSource(credentials, {}))
        self.assertEqual(result.status, "failed")
        self.assertIn("GOOGLE_OAUTH_CLIENT_ID", " ".join(result.problems))
        self.assertEqual(FakeSource.queries, [])

    def test_Supabase_설정이_없으면_RuntimeError(self):
        with self.assertRaises(RuntimeError):
            run_poll_all({}.get)


if __name__ == "__main__":
    unittest.main()
