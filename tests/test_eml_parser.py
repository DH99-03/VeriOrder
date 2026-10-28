import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from vibecoding_project.adapters.eml_parser import MailParseError, parse_eml

MAIL_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "mail"


def read(name: str) -> bytes:
    return (MAIL_DIR / name).read_bytes()


class ParseEmlTest(unittest.TestCase):
    def test_normal_mail_fields(self):
        mail = parse_eml(read("order_normal.eml"))
        self.assertEqual(mail.message_id, "order-normal-0001@sample-restaurant.example")
        self.assertEqual(mail.sender_address, "purchase@sample-restaurant.example")
        self.assertEqual(mail.subject, "5월 3주차 주문 드립니다")
        self.assertIn("양파 50kg 2박스", mail.body_text)
        self.assertIsNone(mail.in_reply_to)
        self.assertEqual(mail.attachments, ())

    def test_mail_date_comes_from_date_header_with_timezone(self):
        mail = parse_eml(read("order_normal.eml"))
        self.assertEqual(mail.mail_date, datetime(2026, 5, 11, 9, 10, tzinfo=timezone(timedelta(hours=9))))

    def test_missing_or_broken_date_header_gives_none(self):
        self.assertIsNone(parse_eml(read("broken_empty_body.eml")).mail_date)
        raw = (
            b"From: a@sample-restaurant.example\nMessage-ID: <d1@sample-restaurant.example>\n"
            b"Date: not a date\nSubject: s\n\nbody\n"
        )
        self.assertIsNone(parse_eml(raw).mail_date)

    def test_revised_mail_keeps_reply_header(self):
        mail = parse_eml(read("order_revised.eml"))
        self.assertEqual(mail.in_reply_to, "order-normal-0001@sample-restaurant.example")

    def test_duplicate_mail_has_same_message_id_as_original(self):
        original = parse_eml(read("order_normal.eml"))
        duplicate = parse_eml(read("order_duplicate.eml"))
        self.assertEqual(original.message_id, duplicate.message_id)

    def test_missing_sender_raises_error_with_cause_and_hint(self):
        with self.assertRaises(MailParseError) as raised:
            parse_eml(read("broken_no_sender.eml"))
        message = str(raised.exception)
        self.assertIn("발신", message)
        self.assertIn("확인", message)

    def test_empty_body_is_parsed_with_empty_text(self):
        mail = parse_eml(read("broken_empty_body.eml"))
        self.assertEqual(mail.body_text.strip(), "")

    def test_html_only_mail_body_is_read_as_text_with_table_rows_on_one_line(self):
        body = parse_eml(read("html_only_order.eml")).body_text.splitlines()
        self.assertIn("양파 | 50kg | 2박스", body)
        self.assertIn("대파 | 10kg | 3박스", body)
        self.assertIn("희망 납기: 2026-06-04 & 납품지: 가상식당 본점", body)

    def test_html_style_script_and_title_are_not_body_text(self):
        text = parse_eml(read("html_only_order.eml")).body_text
        for noise in ("padding", "tracking", "이 글자는 본문이 아니다", "<td>", "&amp;"):
            self.assertNotIn(noise, text)

    def test_plain_part_wins_over_html_when_both_have_text(self):
        raw = (
            b"From: a@sample-restaurant.example\nMessage-ID: <alt-1@sample-restaurant.example>\nSubject: s\n"
            b"MIME-Version: 1.0\nContent-Type: multipart/alternative; boundary=\"B\"\n\n"
            b"--B\nContent-Type: text/plain; charset=UTF-8\n\nplain order\n"
            b"--B\nContent-Type: text/html; charset=UTF-8\n\n<p>html order</p>\n--B--\n"
        )
        self.assertEqual(parse_eml(raw).body_text.strip(), "plain order")

    def test_blank_plain_part_falls_back_to_html(self):
        raw = (
            b"From: a@sample-restaurant.example\nMessage-ID: <alt-2@sample-restaurant.example>\nSubject: s\n"
            b"MIME-Version: 1.0\nContent-Type: multipart/alternative; boundary=\"B\"\n\n"
            b"--B\nContent-Type: text/plain; charset=UTF-8\n\n   \n"
            b"--B\nContent-Type: text/html; charset=UTF-8\n\n<p>html order</p>\n--B--\n"
        )
        self.assertEqual(parse_eml(raw).body_text, "html order")

    def test_garbage_bytes_raise_parse_error(self):
        with self.assertRaises(MailParseError):
            parse_eml(b"\x00\x01\x02 not an email")

    def test_attachment_is_listed_with_filename_and_bytes(self):
        raw = (
            b"From: a@sample-restaurant.example\n"
            b"Message-ID: <att-1@sample-restaurant.example>\n"
            b"Subject: s\n"
            b"MIME-Version: 1.0\n"
            b'Content-Type: multipart/mixed; boundary="B"\n\n'
            b"--B\nContent-Type: text/plain; charset=UTF-8\n\nbody text\n"
            b"--B\nContent-Type: application/octet-stream\n"
            b'Content-Disposition: attachment; filename="order.xlsx"\n'
            b"Content-Transfer-Encoding: base64\n\nUEsDBA==\n--B--\n"
        )
        mail = parse_eml(raw)
        self.assertEqual(len(mail.attachments), 1)
        self.assertEqual(mail.attachments[0].filename, "order.xlsx")
        self.assertEqual(mail.attachments[0].data, b"PK\x03\x04")


if __name__ == "__main__":
    unittest.main()
