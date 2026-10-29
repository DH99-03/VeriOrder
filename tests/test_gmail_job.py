import unittest
from datetime import datetime, timezone
from itertools import count
from pathlib import Path

from vibecoding_project.adapters.gmail_job import poll_inbox, run_poll
from vibecoding_project.adapters.gmail_source import GmailError, MessageRef
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository

MAIL_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "mail"
NOW = datetime(2026, 10, 28, 9, 30, tzinfo=timezone.utc)


def message_id_of(name: str) -> str:
    for line in (MAIL_DIR / name).read_text(encoding="utf-8").splitlines():
        if line.lower().startswith("message-id:"):
            return line.split(":", 1)[1].strip().strip("<>")
    return f"no-id-{name}"


class FakeSource:
    def __init__(self, files, error=None):
        self.files, self.error, self.raw_calls = files, error, []

    def recent_refs(self, limit=25):
        if self.error:
            raise self.error
        return [MessageRef(f"g-{n}", message_id_of(n)) for n in self.files]

    def fetch_raw(self, gmail_id):
        self.raw_calls.append(gmail_id)
        return (MAIL_DIR / gmail_id.removeprefix("g-")).read_bytes()


def poll(source, repo):
    numbers = count(1)
    return poll_inbox(source, repo, now=NOW, new_id=lambda: f"req-{next(numbers)}", owner_id="u-owner")


class PollInboxTest(unittest.TestCase):
    def test_새_메일을_접수하고_출처를_gmail로_남긴다(self):
        repo = MemoryRequestRepository()
        result = poll(FakeSource(["order_normal.eml"]), repo)
        self.assertEqual((result.status, result.received), ("read", 1))
        self.assertEqual(repo.find_by_message_id(message_id_of("order_normal.eml")).source, "gmail")

    def test_다시_불러도_새_접수_건이_늘지_않고_원문도_다시_받지_않는다(self):
        repo, source = MemoryRequestRepository(), FakeSource(["order_normal.eml"])
        poll(source, repo)
        again = poll(source, repo)
        self.assertEqual((again.status, again.received, again.duplicates), ("empty", 0, 1))
        self.assertEqual(len(source.raw_calls), 1)

    def test_읽을_수_없는_메일_한_통이_나머지를_막지_않는다(self):
        repo = MemoryRequestRepository()
        result = poll(FakeSource(["broken_no_sender.eml", "order_normal.eml"]), repo)
        self.assertEqual((result.status, result.received, result.failed), ("read", 1, 1))
        self.assertEqual(len(result.problems), 1)
        self.assertIsNone(repo.find_by_message_id(message_id_of("broken_no_sender.eml")))

    def test_메일_한_통의_DB_거부가_나머지_수신을_막지_않고_사유를_남긴다(self):
        class BrokenLookup(MemoryRequestRepository):
            def find_by_message_id(self, message_id):
                if message_id == message_id_of("broken_no_sender.eml"):
                    raise SupabaseError(400, "404", "Object not found")
                return super().find_by_message_id(message_id)

        repo = BrokenLookup()
        result = poll(FakeSource(["broken_no_sender.eml", "order_normal.eml"]), repo)
        self.assertEqual((result.status, result.received, result.failed), ("read", 1, 1))
        self.assertIn("상태 400", result.problems[0])
        self.assertIn("코드 404", result.problems[0])

    def test_Gmail을_못_읽으면_아무것도_접수하지_않고_못_읽음으로_알린다(self):
        repo = MemoryRequestRepository()
        result = poll(FakeSource(["order_normal.eml"], error=GmailError("갱신 토큰이 만료되었거나 거부되었습니다.")), repo)
        self.assertEqual((result.status, result.received), ("failed", 0))
        self.assertIn("갱신 토큰", result.message)
        self.assertIsNone(repo.find_by_message_id(message_id_of("order_normal.eml")))

    def test_새_메일이_없으면_0이_아니라_없다고_알린다(self):
        result = poll(FakeSource([]), MemoryRequestRepository())
        self.assertEqual((result.status, result.message), ("empty", "새 메일이 없습니다."))

    def test_결과에는_받은_시각이_붙는다(self):
        self.assertEqual(poll(FakeSource([]), MemoryRequestRepository()).as_dict()["checked_at"], NOW.isoformat())


class RunPollTest(unittest.TestCase):
    def test_Gmail_설정이_없으면_값_없이_못_읽음으로_알린다(self):
        result = run_poll({"NEXT_PUBLIC_SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "k", "GMAIL_OWNER_PROFILE_ID": "u"}.get)
        self.assertEqual(result.status, "failed")
        self.assertIn("GMAIL_REFRESH_TOKEN", result.message)

    def test_수신_담당자_설정이_없으면_접수하지_않고_이름만_알린다(self):
        class Source:
            def recent_refs(self, limit):
                raise AssertionError("담당자를 모르면 Gmail을 읽지 않아야 한다")

        result = run_poll({"NEXT_PUBLIC_SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "k"}.get, source=Source())
        self.assertEqual(result.status, "failed")
        self.assertIn("GMAIL_OWNER_PROFILE_ID", result.message)

    def test_Supabase_설정이_없으면_RuntimeError(self):
        with self.assertRaises(RuntimeError):
            run_poll({}.get)


if __name__ == "__main__":
    unittest.main()
