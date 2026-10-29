import unittest
from datetime import datetime, timezone
from itertools import count
from pathlib import Path

from vibecoding_project.adapters.gmail_job import poll_inbox, run_poll
from vibecoding_project.adapters.gmail_source import GmailError, MessageRef
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.adapters.memory_request_repository import MemoryRequestRepository
from tests.test_workflow import MISSING, NORMAL, OWNER, ScriptedModel, World
from vibecoding_project.domain.request import AiStage
from vibecoding_project.domain.workflow import handle_incoming_mail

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


class FlakyModel(ScriptedModel):
    """첫 호출만 실패하고 그다음부터는 정상으로 답한다(모델이 잠깐 오류를 낸 경우)."""

    def extract(self, sources):
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("model down: sk-secret-1234")
        return self.data


def extracting(world, model):
    """Gmail 수신에 붙이는 추출 단계. 업로드와 같은 함수(handle_incoming_mail)를 쓴다."""
    return lambda raw, now, owner_id: handle_incoming_mail(world.context(model), raw, now=now, owner_id=owner_id)


def poll_extract(source, world, model, **options):
    numbers = count(1)
    return poll_inbox(source, world.requests, now=NOW, new_id=lambda: f"req-{next(numbers)}", owner_id=OWNER,
                      process=extracting(world, model), **options)


class ExtractInPollTest(unittest.TestCase):
    """접수함에는 메일이 뜨는데 품목·수량이 비어 있던 문제: Gmail로 받은 메일도 업로드처럼 추출까지 한다."""

    def test_새_메일은_접수와_함께_추출까지_된다(self):
        world, model = World(), ScriptedModel(NORMAL)
        result = poll_extract(FakeSource(["flow_normal.eml"]), world, model)
        request = world.requests.find_by_message_id(message_id_of("flow_normal.eml"))
        self.assertEqual((result.status, result.received, result.failed), ("read", 1, 0))
        self.assertEqual((request.ai_stage, model.calls), (AiStage.EXTRACTED, 1))
        self.assertEqual(world.requests.extractions(request.request_id)[0].status, "ok")

    def test_이미_추출된_메일은_다시_모델을_부르지_않는다(self):
        world, model, source = World(), ScriptedModel(NORMAL), FakeSource(["flow_normal.eml"])
        poll_extract(source, world, model)
        again = poll_extract(source, world, model)
        self.assertEqual((again.status, again.received, again.duplicates, model.calls), ("empty", 0, 1, 1))
        self.assertEqual(len(source.raw_calls), 1)

    def test_추출이_실패한_메일이_나머지를_막지_않고_사유엔_종류만_남는다(self):
        world, model = World(), FlakyModel(NORMAL)
        result = poll_extract(FakeSource(["flow_normal.eml", "flow_missing.eml"]), world, model)
        stuck = world.requests.find_by_message_id(message_id_of("flow_normal.eml"))
        done = world.requests.find_by_message_id(message_id_of("flow_missing.eml"))
        self.assertEqual((result.failed, stuck.ai_stage), (1, AiStage.CLASSIFIED))  # 접수는 됐고 추출만 남았다
        self.assertNotEqual(done.ai_stage, AiStage.CLASSIFIED)
        text = " ".join(result.problems)
        self.assertIn("RuntimeError", text)
        self.assertNotIn("sk-secret", text)  # 원인 문구에 비밀이 섞일 수 있어 종류만 남긴다

    def test_추출이_안_된_접수_건은_다음_호출에서_이어서_처리된다(self):
        world, model, source = World(), FlakyModel(NORMAL), FakeSource(["flow_normal.eml"])
        poll_extract(source, world, model)  # 첫 호출은 모델 오류로 접수만
        request = world.requests.find_by_message_id(message_id_of("flow_normal.eml"))
        self.assertEqual(request.ai_stage, AiStage.CLASSIFIED)
        second = poll_extract(source, world, model)
        self.assertEqual(world.requests.find_by_message_id(message_id_of("flow_normal.eml")).ai_stage, AiStage.EXTRACTED)
        self.assertEqual((second.failed, model.calls), (0, 2))
        self.assertEqual(len(world.requests.extractions(request.request_id)), 1)  # 실패한 시도는 추출 기록을 남기지 않았다

    def test_Gmail_목록에_없는_접수_건도_DB에서_찾아_이어서_처리한다(self):
        world, model = World(), FlakyModel(NORMAL)
        poll_extract(FakeSource(["flow_normal.eml"]), world, model)  # 모델 오류로 접수만 됨
        request = world.requests.find_by_message_id(message_id_of("flow_normal.eml"))
        self.assertEqual(request.ai_stage, AiStage.CLASSIFIED)
        later = poll_extract(FakeSource([]), world, model)  # 라벨이 떼였거나 검색 기간을 넘겨 목록에는 더 이상 나오지 않는다
        self.assertEqual(world.requests.find_by_message_id(message_id_of("flow_normal.eml")).ai_stage, AiStage.EXTRACTED)
        self.assertEqual((later.failed, model.calls), (0, 2))
        self.assertIn("이어서 처리", later.message)

    def test_다른_담당자의_접수_건은_이어서_처리하지_않는다(self):
        world, model = World(), FlakyModel(NORMAL)
        poll_extract(FakeSource(["flow_normal.eml"]), world, model)  # OWNER의 접수 건이 추출 없이 남음
        numbers = count(100)
        poll_inbox(FakeSource([]), world.requests, now=NOW, new_id=lambda: f"req-{next(numbers)}", owner_id="u-someone-else",
                   process=extracting(world, model))
        self.assertEqual(model.calls, 1)
        self.assertEqual(world.requests.find_by_message_id(message_id_of("flow_normal.eml")).ai_stage, AiStage.CLASSIFIED)

    def test_이어서_처리도_한_번에_추출하는_메일_수_한도를_지킨다(self):
        world = World()
        poll_extract(FakeSource(["flow_normal.eml", "flow_missing.eml"]), world, FlakyModel(NORMAL), max_extract=1)  # 한 통은 오류, 한 통은 대기
        model = ScriptedModel(NORMAL)
        poll_extract(FakeSource([]), world, model, max_extract=1)
        self.assertEqual(model.calls, 1)  # 남은 접수 건이 둘이어도 한 번에 한 건만

    def test_한_번에_추출하는_메일_수에_한도가_있고_남은_메일은_다음_호출에서_처리된다(self):
        world, model, source = World(), ScriptedModel(NORMAL), FakeSource(["flow_normal.eml", "flow_missing.eml"])
        first = poll_extract(source, world, model, max_extract=1)
        self.assertEqual((first.received, model.calls), (1, 1))
        self.assertIn("대기", first.message)
        second = poll_extract(source, world, model, max_extract=1)
        self.assertEqual((second.received, model.calls), (1, 2))
        for name in ("flow_normal.eml", "flow_missing.eml"):
            self.assertIsNotNone(world.requests.find_by_message_id(message_id_of(name)))

    def test_제외_대상_메일은_추출하지_않고_건너뛴다(self):
        lines = ["From: promo@shop.example", "Subject: 특가", "Message-ID: <promo-1@shop.example>", "Precedence: bulk",
                 "List-Unsubscribe: <mailto:u@shop.example>", "", "양파 할인 행사", ""]
        raw = "\r\n".join(lines).encode()

        class PromoSource:
            def recent_refs(self, limit=25):
                return [MessageRef("g-1", "promo-1@shop.example")]

            def fetch_raw(self, gmail_id):
                return raw

        world, model = World(), ScriptedModel(NORMAL)
        result = poll_extract(PromoSource(), world, model)
        self.assertEqual((result.skipped, model.calls), (1, 0))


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
