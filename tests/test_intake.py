import unittest
from datetime import datetime, timezone
from itertools import count
from pathlib import Path

from vibecoding_project.adapters.eml_parser import MailParseError, parse_eml
from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository
from vibecoding_project.domain.intake import receive_mail, ForeignMailError
from vibecoding_project.domain.request import AiStage, RequestStatus
from vibecoding_project.domain.request_repository import DuplicateMessageError
from vibecoding_project.domain.roles import Role

MAIL_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "mail"
NOW = datetime(2026, 5, 11, 9, 30, tzinfo=timezone.utc)


def read(name: str) -> bytes:
    return (MAIL_DIR / name).read_bytes()


def ids():
    numbers = count(1)
    return lambda: f"req-{next(numbers)}"


def receive(raw: bytes, repo, new_id=None, owner_id="u-owner"):
    return receive_mail(raw, repo, now=NOW, new_id=new_id or ids(), parse=parse_eml, owner_id=owner_id)


class ReceiveMailTest(unittest.TestCase):
    def test_new_mail_becomes_request_in_application_status(self):
        repo = MemoryRequestRepository()
        raw = read("order_normal.eml")
        result = receive(raw, repo)
        request = result.request
        self.assertFalse(result.duplicate)
        self.assertEqual(request.status, RequestStatus.APPLIED)
        self.assertEqual(request.ai_stage, AiStage.CLASSIFIED)
        self.assertEqual(request.message_id, "order-normal-0001@sample-restaurant.example")
        self.assertEqual(request.sender_address, "purchase@sample-restaurant.example")
        self.assertEqual(request.accepted_at, NOW)
        self.assertEqual(request.mail_date, datetime(2026, 5, 11, 0, 10, tzinfo=timezone.utc))
        self.assertEqual(request.raw_eml, raw)
        self.assertEqual((request.source, request.in_reply_to), ("upload", None))
        self.assertIn("양파 50kg 2박스", request.body_text)
        self.assertEqual(len(repo.all()), 1)

    def test_request_remembers_who_received_it(self):
        repo = MemoryRequestRepository()
        self.assertEqual(receive(read("order_normal.eml"), repo, owner_id="u-hansol").request.owner_id, "u-hansol")

    def test_the_same_mail_from_another_owner_is_refused_without_returning_the_request(self):
        repo = MemoryRequestRepository()
        receive(read("order_normal.eml"), repo, owner_id="u-hansol")
        with self.assertRaises(ForeignMailError):
            receive(read("order_normal.eml"), repo, owner_id="u-other")
        again = receive(read("order_normal.eml"), repo, owner_id="u-hansol")
        self.assertTrue(again.duplicate)
        self.assertEqual(len(repo.all()), 1)

    def test_receiving_a_mail_writes_the_first_history_line_in_the_same_step(self):
        repo = MemoryRequestRepository()
        request = receive(read("order_normal.eml"), repo).request
        first, = repo.history(request.request_id)
        self.assertIsNone(first.from_status)
        self.assertEqual(first.to_status, RequestStatus.APPLIED)
        self.assertEqual((first.actor_role, first.at, first.note), (Role.SYSTEM, NOW, "접수"))

    def test_add_refuses_a_second_request_with_the_same_message_id(self):
        repo = MemoryRequestRepository()
        request = receive(read("order_normal.eml"), repo).request
        with self.assertRaises(DuplicateMessageError):
            repo.add(request, at=NOW)
        self.assertEqual(len(repo.history(request.request_id)), 1)

    def test_same_message_id_creates_no_new_request(self):
        repo = MemoryRequestRepository()
        new_id = ids()
        first = receive(read("order_normal.eml"), repo, new_id)
        second = receive(read("order_duplicate.eml"), repo, new_id)
        self.assertTrue(second.duplicate)
        self.assertEqual(second.request.request_id, first.request.request_id)
        self.assertIn("이미 접수", second.notice)
        self.assertEqual(len(repo.all()), 1)

    def test_revised_mail_with_new_message_id_is_a_separate_request(self):
        repo = MemoryRequestRepository()
        new_id = ids()
        receive(read("order_normal.eml"), repo, new_id)
        result = receive(read("order_revised.eml"), repo, new_id)
        self.assertEqual(result.request.in_reply_to, "order-normal-0001@sample-restaurant.example")
        self.assertFalse(result.duplicate)
        self.assertEqual(len(repo.all()), 2)

    def test_same_input_gives_same_result(self):
        first = receive(read("order_normal.eml"), MemoryRequestRepository())
        second = receive(read("order_normal.eml"), MemoryRequestRepository())
        self.assertEqual(first, second)

    def test_unreadable_mail_raises_and_stores_nothing(self):
        repo = MemoryRequestRepository()
        with self.assertRaises(MailParseError):
            receive(read("broken_no_sender.eml"), repo)
        self.assertEqual(repo.all(), [])

    def test_empty_body_mail_is_still_received(self):
        repo = MemoryRequestRepository()
        result = receive(read("broken_empty_body.eml"), repo)
        self.assertFalse(result.duplicate)

    def test_concurrent_duplicate_is_reported_as_duplicate(self):
        class RacyRepository(MemoryRequestRepository):
            """find가 비어 있다고 답한 직후 다른 요청이 먼저 저장한 상황."""

            def __init__(self):
                super().__init__()
                self.first_lookup = True

            def find_by_message_id(self, message_id):
                if self.first_lookup:
                    self.first_lookup = False
                    receive(read("order_normal.eml"), self)  # 끼어든 요청
                    return None
                return super().find_by_message_id(message_id)

        repo = RacyRepository()
        result = receive(read("order_duplicate.eml"), repo)
        self.assertTrue(result.duplicate)
        self.assertEqual(len(repo.all()), 1)


if __name__ == "__main__":
    unittest.main()
