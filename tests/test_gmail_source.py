import base64
import unittest
from pathlib import Path

from vibecoding_project.adapters.gmail_source import GmailCredentials, GmailError, GmailSource

MAIL_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "mail"
CREDS = GmailCredentials("CLIENT-ID", "CLIENT-SECRET", "REFRESH-TOKEN")


def meta(*headers):
    return {"payload": {"headers": [{"name": n, "value": v} for n, v in headers]}}


class FakeGmail:
    """구글을 부르지 않는 가짜. 호출 기록을 남긴다."""

    def __init__(self, raw: bytes = b"", token_status: int = 200, get_status: int = 200):
        self.raw, self.token_status, self.get_status = raw, token_status, get_status
        self.posts, self.gets = [], []
        self.listing = {"messages": [{"id": "g1"}, {"id": "g2"}, {"id": "g3"}]}
        self.metas = {"g1": meta(("Message-ID", "<a@x>")), "g2": meta(("Message-Id", " b@x ")), "g3": meta(("Subject", "아이디 없음"))}

    def post(self, url, form):
        self.posts.append((url, dict(form)))
        return self.token_status, ({"access_token": "ACCESS"} if self.token_status == 200 else None)

    def get(self, url, headers):
        self.gets.append((url, dict(headers)))
        if self.get_status != 200:
            return self.get_status, None
        if "format=raw" in url:
            return 200, {"raw": base64.urlsafe_b64encode(self.raw).decode().rstrip("=")}
        if "format=metadata" in url:
            return 200, self.metas[url.split("/messages/")[1].split("?")[0]]
        return 200, self.listing

    def source(self):
        return GmailSource(CREDS, http_get=self.get, post=self.post)


class GmailSourceTest(unittest.TestCase):
    def test_갱신_토큰으로_접근_토큰을_받아_한_번만_쓴다(self):
        fake = FakeGmail()
        fake.source().recent_refs()
        self.assertEqual(len(fake.posts), 1)
        form = fake.posts[0][1]
        self.assertEqual((form["grant_type"], form["refresh_token"]), ("refresh_token", "REFRESH-TOKEN"))
        self.assertTrue(all(h["Authorization"] == "Bearer ACCESS" for _, h in fake.gets))

    def test_Message_ID의_꺾쇠와_공백을_떼고_없는_메일은_건너뛴다(self):
        refs = FakeGmail().source().recent_refs()
        self.assertEqual([(r.gmail_id, r.message_id) for r in refs], [("g1", "a@x"), ("g2", "b@x")])

    def test_원문을_바이트로_돌려준다(self):
        raw = (MAIL_DIR / "order_normal.eml").read_bytes()
        self.assertEqual(FakeGmail(raw=raw).source().fetch_raw("g1"), raw)

    def test_토큰이_거부되면_값이_없는_안내를_낸다(self):
        with self.assertRaises(GmailError) as caught:
            FakeGmail(token_status=400).source().recent_refs()
        message = str(caught.exception)
        self.assertIn("갱신 토큰", message)
        self.assertNotIn("REFRESH-TOKEN", message)
        self.assertNotIn("CLIENT-SECRET", message)

    def test_접근이_거부되면_안내를_낸다(self):
        with self.assertRaises(GmailError):
            FakeGmail(get_status=401).source().recent_refs()

    def test_연결이_안_되면_안내를_낸다(self):
        def broken(url, headers):
            raise OSError("boom")
        with self.assertRaises(GmailError) as caught:
            GmailSource(CREDS, http_get=broken, post=FakeGmail().post).recent_refs()
        self.assertNotIn("boom", str(caught.exception))

    def test_설정이_하나라도_없으면_안내를_낸다(self):
        values = {"GMAIL_CLIENT_ID": "a", "GMAIL_CLIENT_SECRET": "b"}
        with self.assertRaises(GmailError) as caught:
            GmailCredentials.from_setting(values.get)
        self.assertIn("GMAIL_REFRESH_TOKEN", str(caught.exception))
        self.assertEqual(GmailCredentials.from_setting({**values, "GMAIL_REFRESH_TOKEN": "c"}.get).refresh_token, "c")


if __name__ == "__main__":
    unittest.main()
