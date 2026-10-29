import unittest
from datetime import datetime, timezone
from decimal import Decimal

from vibecoding_project.adapters.memory_agreement_reader import MemoryAgreementReader
from vibecoding_project.domain.chat import AgreementFact, AgreementKind
from vibecoding_project.domain.chat_readers import NewestFirstReader

C, P, K = "c-1", "p-1", AgreementKind.UNIT_PRICE


def fact(agreement_id, hour, state="current", origin="agreement", number="1200"):
    return AgreementFact(
        agreement_id=agreement_id, customer_id=C, product_id=P, kind=K, value_number=Decimal(number), value_date=None, unit="kg",
        currency="KRW", summary="s", state=state, source_mail_id="m-" + agreement_id, request_id="r-" + agreement_id,
        recorded_at=None if hour is None else datetime(2026, 10, 29, hour, tzinfo=timezone.utc), origin=origin)


def combined(agreements, orders):
    return NewestFirstReader([MemoryAgreementReader(agreements), MemoryAgreementReader(orders)])


class NewestFirstTest(unittest.TestCase):
    def test_the_most_recently_recorded_value_is_current_and_the_other_becomes_previous(self):
        both = combined([fact("a1", 10)], [fact("o1", 11, origin="order", number="1300")])
        self.assertEqual(both.current(C, P, K).agreement_id, "o1")
        previous = both.superseded(C, P, K)
        self.assertEqual([(f.agreement_id, f.state) for f in previous], [("a1", "superseded")])

    def test_a_newer_agreement_beats_an_older_order(self):
        both = combined([fact("a1", 12)], [fact("o1", 11, origin="order")])
        self.assertEqual(both.current(C, P, K).agreement_id, "a1")
        self.assertEqual([f.agreement_id for f in both.superseded(C, P, K)], ["o1"])

    def test_previous_values_from_both_sources_come_newest_first(self):
        both = combined([fact("a0", 8, "superseded"), fact("a1", 12)], [fact("o0", 9, "superseded", "order"), fact("o1", 11, origin="order")])
        self.assertEqual([f.agreement_id for f in both.superseded(C, P, K)], ["o1", "o0", "a0"])

    def test_nothing_found_and_one_source_only(self):
        self.assertIsNone(combined([], []).current(C, P, K))
        self.assertEqual(combined([], []).superseded(C, P, K), ())
        only = combined([], [fact("o1", 11, origin="order")])
        self.assertEqual(only.current(C, P, K).agreement_id, "o1")

    def test_a_value_without_a_recorded_time_loses_to_one_with_a_time(self):
        both = combined([fact("a1", None)], [fact("o1", 1, origin="order")])
        self.assertEqual(both.current(C, P, K).agreement_id, "o1")


if __name__ == "__main__":
    unittest.main()
