import base64
import email
import unittest
from email.header import decode_header, make_header

from vibecoding_project.adapters.gmail_sender import GmailSender
from vibecoding_project.adapters.gmail_source import API_URL, GmailCredentials
from vibecoding_project.domain.outbound import MailSendError

CREDENTIALS = GmailCredentials("client-id-1", "client-secret-1", "refresh-token-1")


class Network:
    """토큰 갱신(양식)과 메일 보내기(JSON)를 흉내 낸다. 상태 코드를 바꿔 실패를 만든다."""

    def __init__(self, token_status=200, send_status=200, error=None):
        self.token_status, self.send_status, self.error = token_status, send_status, error
        self.forms, self.sends = [], []

    def post_form(self, url, form):
        if self.error:
            raise self.error
        self.forms.append((url, dict(form)))
        return self.token_status, ({"access_token": "ACCESS-1"} if self.token_status == 200 else None)

    def post_json(self, url, headers, payload):
        if self.error:
            raise self.error
        self.sends.append((url, dict(headers), payload))
        return self.send_status, ({"id": "g1"} if self.send_status == 200 else None)


def sender(network):
    return GmailSender(CREDENTIALS, "me@gmail.example", post_form=network.post_form, post_json=network.post_json)


def parsed(network, index=0):
    raw = network.sends[index][2]["raw"]
    return email.message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))


class SendTest(unittest.TestCase):
    def test_a_message_is_posted_to_gmail_with_the_access_token_and_a_utf8_mime_body(self):
        network = Network()
        sender(network).send("buyer@company.com", "양파 수량 확인", "수량을 알려 주세요.\n감사합니다.")
        (url, headers, payload), = network.sends
        self.assertEqual(url, f"{API_URL}/messages/send")
        self.assertEqual(headers["Authorization"], "Bearer ACCESS-1")
        message = parsed(network)
        self.assertEqual((message["To"], message["From"]), ("buyer@company.com", "me@gmail.example"))
        self.assertEqual(str(make_header(decode_header(message["Subject"]))), "양파 수량 확인")
        self.assertEqual(message.get_payload(decode=True).decode("utf-8").strip(), "수량을 알려 주세요.\n감사합니다.")

    def test_the_refresh_token_is_exchanged_once_for_several_sends(self):
        network = Network()
        gmail = sender(network)
        gmail.send("a@company.com", "하나", "본문")
        gmail.send("b@company.com", "둘", "본문")
        self.assertEqual(len(network.forms), 1)
        self.assertEqual(network.forms[0][1]["refresh_token"], "refresh-token-1")
        self.assertEqual(len(network.sends), 2)

    def test_google_refusals_ask_for_a_reconnect_and_never_leak_secrets(self):
        for network in (Network(token_status=400), Network(send_status=401), Network(send_status=403)):
            with self.assertRaises(MailSendError) as caught:
                sender(network).send("buyer@company.com", "제목", "본문")
            text = str(caught.exception)
            self.assertIn("다시 연결", text)
            for secret in ("refresh-token-1", "client-secret-1", "ACCESS-1"):
                self.assertNotIn(secret, text)

    def test_other_failures_are_reported_without_a_reconnect_hint(self):
        for network in (Network(send_status=500), Network(token_status=503), Network(error=OSError("boom"))):
            with self.assertRaises(MailSendError) as caught:
                sender(network).send("buyer@company.com", "제목", "본문")
            self.assertNotIn("다시 연결", str(caught.exception))

    def test_example_addresses_are_refused_before_any_network_call(self):
        for address in ("order@gasang-sikdang.example", "a@example.com", "a@mail.example.org", "x@foo.test", "x@localhost", "x@bad.invalid"):
            network = Network()
            with self.assertRaises(MailSendError) as caught:
                sender(network).send(address, "제목", "본문")
            self.assertIn("예시용", str(caught.exception))
            self.assertEqual((network.forms, network.sends), ([], []))

    def test_a_line_break_in_the_address_or_subject_is_refused(self):
        for to, subject in (("a@company.com\nBcc: x@company.com", "제목"), ("a@company.com", "제목\nBcc: x@company.com")):
            network = Network()
            with self.assertRaises(MailSendError):
                sender(network).send(to, subject, "본문")
            self.assertEqual(network.sends, [])


if __name__ == "__main__":
    unittest.main()
