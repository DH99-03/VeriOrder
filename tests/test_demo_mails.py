import json
import unittest
from pathlib import Path

from vibecoding_project.adapters.eml_parser import parse_eml

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "fixtures" / "demo"
TAG = "0000abcd"


def _mails():
    return [(path.name, parse_eml(path.read_bytes().replace(b"{TAG}", TAG.encode()))) for path in sorted(DEMO.glob("*.eml"))]


class DemoMailsTest(unittest.TestCase):
    def test_every_demo_mail_is_readable_and_has_a_body(self):
        mails = _mails()
        self.assertEqual(len(mails), 8)
        for name, mail in mails:
            self.assertTrue(mail.subject, name)
            self.assertGreater(len(mail.body_text), 80, name)

    def test_senders_are_registered_virtual_customers(self):
        customers = json.loads((ROOT / "fixtures" / "catalog" / "customers.json").read_text(encoding="utf-8"))["customers"]
        registered = {address for customer in customers for address in customer["sender_addresses"]}
        for name, mail in _mails():
            self.assertIn(mail.sender_address, registered, name)
            self.assertTrue(mail.sender_address.endswith(".example"), name)

    def test_message_ids_are_unique_and_carry_the_owner_tag(self):
        ids = [mail.message_id for _, mail in _mails()]
        self.assertEqual(len(set(ids)), len(ids))
        for message_id in ids:
            self.assertIn(TAG, message_id)

    def test_the_revision_mail_points_at_the_first_order(self):
        mails = dict(_mails())
        first, revised = mails["01_weekly_order.eml"], mails["04_revised_qty.eml"]
        self.assertEqual(revised.in_reply_to, first.message_id)


if __name__ == "__main__":
    unittest.main()
