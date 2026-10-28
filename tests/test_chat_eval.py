import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from vibecoding_project.adapters.graphs.chat_eval import (
    EVAL_FILE, CaseResult, EvalCase, build_graph, load_eval, main, render, run_cases, summarize)
from vibecoding_project.domain.chat import ChatAnswer, ChatIntent
from vibecoding_project.adapters.graphs.chat_graph import ChatResult


def case(expected, category="현재 값", cid="X1"):
    from vibecoding_project.domain.chat import Classification

    return EvalCase(cid, category, "q", Classification(ChatIntent.CURRENT_VALUE), expected)


class FakeGraph:
    def __init__(self, answer):
        self.answer = answer

    def ask(self, question, history=()):
        return ChatResult(self.answer, ())


EXPECTED = {"intent": "current_value", "contains": ["1,400원"], "not_contains": ["1,300"], "refused": False,
            "sources": ["m-1"], "clarification": False}


class JudgeTest(unittest.TestCase):
    def judge(self, answer):
        (result,) = run_cases([case(EXPECTED)], FakeGraph(answer), timer=lambda: 0.0)
        return result

    def test_a_matching_answer_passes(self):
        from vibecoding_project.domain.chat import Source

        answer = ChatAnswer("가상식당 양파 현재 합의 단가: 1,400원", ChatIntent.CURRENT_VALUE, sources=(Source("mail", "m-1", None, "근거"),))
        self.assertEqual(self.judge(answer), CaseResult("X1", "현재 값", True, (), "current_value", 0.0))

    def test_each_kind_of_mistake_is_reported_with_its_reason(self):
        from vibecoding_project.domain.chat import Source

        good = Source("mail", "m-1", None, "근거")
        cases = {
            "값 없음": ChatAnswer("확인할 수 없음", ChatIntent.CURRENT_VALUE, sources=(good,)),
            "금지 값 포함": ChatAnswer("1,400원 이전 1,300원", ChatIntent.CURRENT_VALUE, sources=(good,)),
            "근거 다름": ChatAnswer("1,400원", ChatIntent.CURRENT_VALUE, sources=(Source("mail", "m-9", None, "x"),)),
            "거부 다름": ChatAnswer("1,400원", ChatIntent.CURRENT_VALUE, refused=True, sources=(good,)),
            "의도 다름": ChatAnswer("1,400원", ChatIntent.EVIDENCE, sources=(good,)),
            "되묻기 다름": ChatAnswer("1,400원", ChatIntent.CURRENT_VALUE, sources=(good,), clarification="어느 거래처?"),
        }
        for name, answer in cases.items():
            with self.subTest(name):
                result = self.judge(answer)
                self.assertFalse(result.passed)
                self.assertTrue(result.failures)


class SummaryTest(unittest.TestCase):
    def test_rates_by_category_and_overall(self):
        results = [CaseResult("A1", "현재 값", True, (), "current_value", 1.0), CaseResult("A2", "현재 값", False, ("값",), "current_value", 3.0),
                   CaseResult("D1", "시킴 거부", True, (), "action_request", 2.0)]
        summary = summarize(results)
        self.assertEqual((summary["total"], summary["passed"]), (3, 2))
        self.assertEqual(summary["by_category"]["현재 값"], (1, 2))
        self.assertAlmostEqual(summary["mean_ms"], 2.0)

    def test_the_report_marks_the_data_as_fictional_and_unmeasured_things_as_such(self):
        text = render([CaseResult("A1", "현재 값", True, (), "current_value", 1.0)], "고정 분류기")
        for part in ("가상 자료", "실제 현업 성과가 아니다", "측정 안 함", "PASS", "고정 분류기"):
            self.assertIn(part, text)


class FixtureTest(unittest.TestCase):
    def test_the_fixture_has_twenty_unique_questions_in_five_categories(self):
        facts, cases = load_eval(EVAL_FILE)
        self.assertEqual(len(cases), 20)
        self.assertEqual(len({c.id for c in cases}), 20)
        self.assertEqual({c.category for c in cases}, {"현재 값", "근거·이전 값", "근거 없음", "시킴 거부", "되묻기·범위 밖"})
        mails = {f.source_mail_id for f in facts}
        for c in cases:
            self.assertTrue(set(c.expected["sources"]) <= mails, c.id)

    def test_every_question_passes_with_the_recorded_classification_at_the_rule_layer(self):
        facts, cases = load_eval(EVAL_FILE)
        results = run_cases(cases, build_graph(facts, cases))
        failed = [(r.case_id, r.failures) for r in results if not r.passed]
        self.assertEqual(failed, [])

    def test_the_questions_that_must_be_refused_are_exactly_the_order_questions(self):
        _, cases = load_eval(EVAL_FILE)
        self.assertEqual(sorted(c.id for c in cases if c.expected["refused"]), ["D1", "D2", "D3", "D4"])


class MainTest(unittest.TestCase):
    def run_main(self, argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(argv)
        return code, out.getvalue()

    def test_the_default_run_prints_the_table_and_exits_zero(self):
        code, text = self.run_main([])
        self.assertEqual(code, 0)
        self.assertIn("20개 중 20개", text)
        self.assertIn("가상 자료", text)

    def test_the_live_model_option_without_a_key_stops_with_a_clear_message(self):
        import os
        import tempfile
        from unittest import mock

        # 저장소 밖의 빈 폴더와 비워 둔 환경변수로 키가 없는 상태를 만든다(저장소의 .env에 키가 있어도 이 시험은 그대로 통과해야 한다)
        with tempfile.TemporaryDirectory() as empty, mock.patch.dict(os.environ, {"LLM_API_KEY": "", "LLM_MODEL": ""}):
            code, text = self.run_main(["--live-model", "--env-root", empty])
        self.assertEqual(code, 2)
        self.assertIn("LLM_API_KEY", text)


    def test_the_questions_option_runs_another_question_file(self):
        import tempfile

        raw = json.loads(EVAL_FILE.read_text(encoding="utf-8"))
        raw["questions"] = raw["questions"][:3]
        with tempfile.TemporaryDirectory() as folder:
            other = Path(folder) / "other.json"
            other.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
            code, text = self.run_main(["--questions", str(other)])
        self.assertEqual(code, 0)
        self.assertIn("3개 중 3개", text)

    def test_a_missing_question_file_stops_with_a_clear_message(self):
        code, text = self.run_main(["--questions", "없는파일.json"])
        self.assertEqual(code, 2)
        self.assertIn("없는파일.json", text)


if __name__ == "__main__":
    unittest.main()
