import unittest
from datetime import datetime, timezone

from vibecoding_project.adapters.graphs.trace import MAX_SUMMARY_CHARS, StepRecord, safe_summary, traced

T0 = datetime(2026, 10, 28, 9, 0, tzinfo=timezone.utc)


class Clock:
    def __init__(self, *ticks):
        self.ticks = list(ticks)

    def __call__(self):
        return self.ticks.pop(0)


class SafeSummaryTest(unittest.TestCase):
    def test_short_plain_text_is_unchanged(self):
        self.assertEqual(safe_summary("intent=current_value"), "intent=current_value")

    def test_long_text_is_cut_so_whole_originals_never_get_in(self):
        cut = safe_summary("가" * (MAX_SUMMARY_CHARS + 50))
        self.assertLessEqual(len(cut), MAX_SUMMARY_CHARS + 1)  # 끝의 줄임표 한 글자
        self.assertTrue(cut.endswith("…"))

    def test_key_like_strings_are_masked(self):
        for secret in ("sk-" "ant-api03-ABCDEFGHIJKLMNOP", "eyJ" "hbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.abc.def",
                       "sb_secret_ABCDEFGHIJ", "sb_publishable_ABCDEFGHIJ", "Bearer abcdefghijklmnopqrstuv"):
            with self.subTest(secret):
                masked = safe_summary(f"token={secret} 끝")
                self.assertNotIn(secret, masked)
                self.assertIn("***", masked)


class TracedTest(unittest.TestCase):
    def test_node_result_is_kept_and_one_record_is_added_with_the_duration(self):
        node = traced("classify", lambda state: {"x": 1}, lambda update: f"x={update['x']}",
                      clock=Clock(10.0, 10.25), now=lambda: T0)
        result = node({})
        self.assertEqual(result["x"], 1)
        (record,) = result["steps"]
        self.assertEqual((record.name, record.started_at, record.duration_ms, record.summary),
                         ("classify", T0, 250.0, "x=1"))

    def test_a_failing_node_is_not_hidden_and_leaves_no_record(self):
        def boom(state):
            raise RuntimeError("실패")

        node = traced("lookup", boom, lambda update: "", clock=Clock(0.0, 1.0), now=lambda: T0)
        with self.assertRaises(RuntimeError):
            node({})

    def test_record_as_dict_has_only_name_time_duration_and_summary(self):
        record = StepRecord("lookup", T0, 1.5, "found=1")
        self.assertEqual(record.as_dict(), {"name": "lookup", "started_at": T0.isoformat(), "duration_ms": 1.5, "summary": "found=1"})

    def test_summary_is_masked_even_when_the_node_returns_a_secret(self):
        node = traced("x", lambda s: {}, lambda update: "key=sk-" "ant-api03-ABCDEFGHIJKLMNOP", clock=Clock(0.0, 0.0), now=lambda: T0)
        self.assertNotIn("sk-" "ant", node({})["steps"][0].summary)


if __name__ == "__main__":
    unittest.main()
