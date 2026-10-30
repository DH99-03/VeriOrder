import unittest
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

from vibecoding_project.adapters.gmail_oauth import Granted, OAuthClient, sign_state
from vibecoding_project.adapters.gmail_source import GmailError
from vibecoding_project.adapters.supabase_rest import SupabaseError
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.auth import Caller
from vibecoding_project.entrypoints.gmail_connect import GmailConnectDependencies, finish, start
from vibecoding_project.entrypoints.http import HttpError, HttpRequest

NOW = datetime(2026, 10, 28, 9, 30, tzinfo=timezone.utc)
SECRET = "state-secret"
CLIENT = OAuthClient("client-id", "client-secret", "https://app.example.test")


def deps(role=Role.GENERAL, *, exchange=None, save=None, taken_by=None):
    saved = []

    def default_save(profile_id, email, token):
        saved.append((profile_id, email, token))
        return "conn-1"

    return GmailConnectDependencies(
        authenticate=lambda header: Caller("user-1", role, "jwt"), client=CLIENT, state_secret=SECRET, now=lambda: NOW,
        save=save or default_save, exchange=exchange or (lambda client, code: Granted("A", "R")),
        email_of=lambda token: "demo@x.test", **({"taken_by": taken_by} if taken_by else {})), saved


def request(method="POST"):
    return HttpRequest(method, {"authorization": "Bearer jwt"}, b"", {}.get)


class StartTest(unittest.TestCase):
    def test_일반_사용자에게_로그인한_사람이_담긴_동의_화면_주소를_준다(self):
        dependencies, _ = deps()
        response = start(request(), dependencies)
        state = parse_qs(urlsplit(response.body["url"]).query)["state"][0]
        self.assertEqual(response.status, 200)
        self.assertEqual(urlsplit(response.body["url"]).netloc, "accounts.google.com")
        self.assertEqual(finish({"code": "C", "state": state}, dependencies).rsplit("=", 1)[1], "connected")

    def test_POST가_아니면_거부한다(self):
        with self.assertRaises(HttpError) as caught:
            start(request("GET"), deps()[0])
        self.assertEqual(caught.exception.status, 405)

    def test_경영과_관리자는_연결할_수_없다(self):
        for role in (Role.MANAGEMENT, Role.ADMIN):
            with self.subTest(role=role), self.assertRaises(HttpError) as caught:
                start(request(), deps(role)[0])
            self.assertEqual(caught.exception.status, 403)


class FinishTest(unittest.TestCase):
    def good_state(self):
        return sign_state("user-1", NOW, SECRET)

    def test_코드를_열쇠로_바꿔_로그인한_사람의_연결로_저장하고_연결_화면으로_보낸다(self):
        dependencies, saved = deps()
        target = finish({"code": "C", "state": self.good_state()}, dependencies)
        self.assertEqual(target, "https://app.example.test/settings/mail?gmail=connected")
        self.assertEqual(saved, [("user-1", "demo@x.test", "R")])

    def test_사용자가_동의를_취소하면_저장하지_않는다(self):
        dependencies, saved = deps()
        self.assertTrue(finish({"error": "access_denied", "state": self.good_state()}, dependencies).endswith("gmail=denied"))
        self.assertEqual(saved, [])

    def test_코드나_state가_없거나_서명이_틀리면_저장하지_않는다(self):
        dependencies, saved = deps()
        forged = sign_state("user-1", NOW, "other-secret")
        for query in ({}, {"code": "C"}, {"state": self.good_state()}, {"code": "C", "state": forged}, {"code": "C", "state": "x.y"}):
            with self.subTest(query=query):
                self.assertTrue(finish(query, dependencies).endswith("gmail=invalid"))
        self.assertEqual(saved, [])

    def test_다른_계정이_이미_연결한_Gmail은_저장하지_않고_taken으로_알린다(self):
        # 2026-10-29: 두 계정이 같은 Gmail을 연결해 먼저 연결한 계정이 새 메일을 가져갔다. 막지 않으면 조용히 엉뚱한 접수함으로 간다
        dependencies, saved = deps(taken_by=lambda email: "user-2")
        target = finish({"code": "C", "state": self.good_state()}, dependencies)
        self.assertEqual(target, "https://app.example.test/settings/mail?gmail=taken")
        self.assertEqual(saved, [])

    def test_같은_계정이_다시_연결하거나_아무도_안_쓰는_Gmail이면_저장한다(self):
        for owner in ("user-1", None):
            with self.subTest(owner=owner):
                dependencies, saved = deps(taken_by=lambda email, owner=owner: owner)
                self.assertTrue(finish({"code": "C", "state": self.good_state()}, dependencies).endswith("gmail=connected"))
                self.assertEqual(saved, [("user-1", "demo@x.test", "R")])

    def test_연결_여부를_조회하다_DB가_실패하면_failed로_알리고_저장하지_않는다(self):
        def db_down(email):
            raise SupabaseError(500, "", "boom")

        dependencies, saved = deps(taken_by=db_down)
        self.assertTrue(finish({"code": "C", "state": self.good_state()}, dependencies).endswith("gmail=failed"))
        self.assertEqual(saved, [])

    def test_구글이나_DB가_실패하면_failed로_알리고_저장하지_않는다(self):
        def refused(client, code):
            raise GmailError("구글이 연결을 승인하지 않았습니다.")

        def db_down(profile_id, email, token):
            raise SupabaseError(500, "", "boom")

        for kwargs in ({"exchange": refused}, {"save": db_down}):
            with self.subTest(kwargs=list(kwargs)):
                dependencies, saved = deps(**kwargs)
                target = finish({"code": "C", "state": self.good_state()}, dependencies)
                self.assertTrue(target.endswith("gmail=failed"))
                self.assertNotIn("boom", target)
                self.assertEqual(saved, [])


if __name__ == "__main__":
    unittest.main()
