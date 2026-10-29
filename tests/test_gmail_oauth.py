import unittest
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlsplit

from vibecoding_project.adapters.gmail_oauth import (
    OAuthClient,
    account_email,
    authorization_url,
    exchange_code,
    sign_state,
    verify_state,
)
from vibecoding_project.adapters.gmail_source import GmailError

NOW = datetime(2026, 10, 28, 9, 30, tzinfo=timezone.utc)
SECRET = "state-secret"
CLIENT = OAuthClient("client-id", "client-secret", "https://app.example.test")


class StateTest(unittest.TestCase):
    def test_서명한_사용자를_그대로_돌려준다(self):
        self.assertEqual(verify_state(sign_state("user-1", NOW, SECRET), NOW, SECRET), "user-1")

    def test_다른_비밀로_서명한_요청은_거부한다(self):
        with self.assertRaises(GmailError):
            verify_state(sign_state("user-1", NOW, "other-secret"), NOW, SECRET)

    def test_사용자_부분을_바꾸면_거부한다(self):
        forged = sign_state("attacker", NOW, SECRET).split(".")[0] + "." + sign_state("user-1", NOW, SECRET).split(".")[1]
        with self.assertRaises(GmailError):
            verify_state(forged, NOW, SECRET)

    def test_10분이_지나면_거부하고_10분_안이면_받는다(self):
        state = sign_state("user-1", NOW, SECRET)
        self.assertEqual(verify_state(state, NOW + timedelta(minutes=9), SECRET), "user-1")
        with self.assertRaises(GmailError):
            verify_state(state, NOW + timedelta(minutes=11), SECRET)

    def test_깨진_값은_오류로_거부한다(self):
        for broken in ("", "abc", "abc.def", "!!!.sig", "."):
            with self.subTest(broken=broken), self.assertRaises(GmailError):
                verify_state(broken, NOW, SECRET)


class AuthorizationUrlTest(unittest.TestCase):
    def test_읽기_권한과_장기_열쇠를_요청한다(self):
        url = urlsplit(authorization_url(CLIENT, "STATE"))
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.assertEqual(url.netloc, "accounts.google.com")
        self.assertEqual(query["scope"].split(), ["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.send"])  # 받기와 보내기, 지우기·고치기는 요청하지 않는다
        self.assertEqual((query["access_type"], query["prompt"], query["state"]), ("offline", "consent", "STATE"))
        self.assertEqual(query["redirect_uri"], "https://app.example.test/api/gmail_connect_callback")
        self.assertNotIn("client-secret", url.query)


class ExchangeCodeTest(unittest.TestCase):
    def test_코드를_열쇠로_바꾼다(self):
        seen = []

        def post(url, form):
            seen.append(form)
            return 200, {"access_token": "A", "refresh_token": "R"}

        granted = exchange_code(CLIENT, "CODE", post=post)
        self.assertEqual((granted.access_token, granted.refresh_token), ("A", "R"))
        self.assertEqual((seen[0]["grant_type"], seen[0]["code"], seen[0]["redirect_uri"]),
                         ("authorization_code", "CODE", CLIENT.redirect_uri))

    def test_장기_열쇠가_없으면_다시_연결하라고_안내한다(self):
        with self.assertRaises(GmailError) as caught:
            exchange_code(CLIENT, "CODE", post=lambda url, form: (200, {"access_token": "A"}))
        self.assertIn("다시 연결", str(caught.exception))

    def test_구글이_거부하거나_연결이_안_되면_값_없는_안내를_낸다(self):
        def refused(url, form):
            return 400, None

        def offline(url, form):
            raise OSError("boom client-secret")

        for post in (refused, offline):
            with self.subTest(post=post.__name__), self.assertRaises(GmailError) as caught:
                exchange_code(CLIENT, "CODE", post=post)
            self.assertNotIn("client-secret", str(caught.exception))


class AccountEmailTest(unittest.TestCase):
    def test_Gmail_주소를_읽는다(self):
        seen = []

        def get(url, headers):
            seen.append(headers)
            return 200, {"emailAddress": "demo@x.test"}

        self.assertEqual(account_email("A", get=get), "demo@x.test")
        self.assertEqual(seen[0]["Authorization"], "Bearer A")

    def test_주소를_못_읽으면_오류(self):
        with self.assertRaises(GmailError):
            account_email("A", get=lambda url, headers: (200, {}))


class OAuthClientTest(unittest.TestCase):
    def test_설정에서_만들고_끝의_슬래시를_뗀다(self):
        values = {"GOOGLE_OAUTH_CLIENT_ID": "i", "GOOGLE_OAUTH_CLIENT_SECRET": "s", "APP_BASE_URL": "https://a.test/"}
        self.assertEqual(OAuthClient.from_setting(values.get).redirect_uri, "https://a.test/api/gmail_connect_callback")

    def test_빠진_설정은_이름만_알린다(self):
        with self.assertRaises(GmailError) as caught:
            OAuthClient.from_setting({"GOOGLE_OAUTH_CLIENT_SECRET": "very-secret"}.get)
        self.assertIn("GOOGLE_OAUTH_CLIENT_ID", str(caught.exception))
        self.assertNotIn("very-secret", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
