import json
import unittest
from datetime import datetime, timezone

from tests.test_workflow import NORMAL, ROOT, World, ScriptedModel
from vibecoding_project.domain.roles import Role
from vibecoding_project.domain.workflow import WorkflowContext
from vibecoding_project.entrypoints.auth import AuthError, Caller, authenticate
from vibecoding_project.entrypoints.http import HttpError, HttpRequest, dispatch
from vibecoding_project.entrypoints.upload import UploadDependencies, upload

NOW = datetime(2026, 10, 27, 9, 30, tzinfo=timezone.utc)
URL, ANON = "https://x.supabase.co", "sb_publishable_T"
UID = "00000000-0000-4000-8000-000000000009"


def request(method="POST", headers=None, body=b"", setting=lambda name: None) -> HttpRequest:
    return HttpRequest(method, {k.lower(): v for k, v in (headers or {}).items()}, body, setting)


class DispatchTest(unittest.TestCase):
    def test_http_error_keeps_its_status_and_message(self):
        def handle(_):
            raise HttpError(403, "권한이 없습니다")

        response = dispatch(handle, request())
        self.assertEqual((response.status, response.body), (403, {"error": "권한이 없습니다"}))

    def test_unexpected_error_is_a_generic_500_without_details(self):
        def handle(_):
            raise RuntimeError("secret detail sb_secret_X")

        response = dispatch(handle, request())
        self.assertEqual(response.status, 500)
        self.assertNotIn("secret", json.dumps(response.body))


class Auth:
    """/auth/v1/user 응답과 profiles 조회를 흉내 낸다."""

    def __init__(self, user_status=200, role="general"):
        self.user_status, self.role, self.calls = user_status, role, []

    def transport(self, method, url, headers, data):
        self.calls.append((method, url, dict(headers)))
        if url.endswith("/auth/v1/user"):
            return self.user_status, ({"id": UID} if self.user_status == 200 else {"msg": "invalid"})
        return 200, ([{"id": UID, "role": self.role}] if self.role else [])


def check(authorization, auth):
    from vibecoding_project.adapters.supabase_rw import SupabaseRw
    service = SupabaseRw(URL, "sb_secret_T", transport=auth.transport)
    return authenticate(authorization, url=URL, anon_key=ANON, rest=service, transport=auth.transport)


class AuthenticateTest(unittest.TestCase):
    def test_valid_token_gives_the_user_and_the_role_from_profiles(self):
        auth = Auth()
        caller = check("Bearer USER.JWT", auth)
        self.assertEqual(caller, Caller(UID, Role.GENERAL, "USER.JWT"))
        method, url, headers = auth.calls[0]
        self.assertEqual((method, headers["apikey"], headers["Authorization"]), ("GET", ANON, "Bearer USER.JWT"))

    def test_executive_role_maps_to_management(self):
        self.assertEqual(check("Bearer T", Auth(role="executive")).role, Role.MANAGEMENT)

    def test_missing_or_malformed_header_is_401_without_calling_the_server(self):
        for header in (None, "", "Basic abc", "Bearer "):
            with self.subTest(header):
                auth = Auth()
                with self.assertRaises(AuthError) as caught:
                    check(header, auth)
                self.assertEqual(caught.exception.status, 401)
                self.assertEqual(auth.calls, [])

    def test_rejected_token_is_401(self):
        with self.assertRaises(AuthError) as caught:
            check("Bearer BAD", Auth(user_status=401))
        self.assertEqual(caught.exception.status, 401)

    def test_user_without_a_profile_is_403(self):
        with self.assertRaises(AuthError) as caught:
            check("Bearer T", Auth(role=None))
        self.assertEqual(caught.exception.status, 403)


def deps(world: World, role=Role.GENERAL, data=NORMAL, caller_id=UID):
    def authenticate_fake(header):
        if header != "Bearer GOOD":
            raise AuthError(401, "로그인이 필요합니다")
        return Caller(caller_id, role, "GOOD")

    context = lambda: world.context(ScriptedModel(data))  # noqa: E731
    return UploadDependencies(authenticate_fake, context, lambda: NOW)


def eml(name="flow_normal.eml") -> bytes:
    return (ROOT / "mail" / name).read_bytes()


def post(world, body=None, header="Bearer GOOD", **options):
    return dispatch(lambda r: upload(r, deps(world, **options)),
                    request(headers={"Authorization": header} if header else {}, body=eml() if body is None else body))


class UploadTest(unittest.TestCase):
    def test_general_user_uploads_and_gets_the_screen_data(self):
        world = World()
        response = post(world)
        self.assertEqual(response.status, 200)
        body = response.body
        self.assertEqual((body["request"]["status"], body["request"]["ai_stage"], body["duplicate"]), ("requested", "extracted", False))
        self.assertEqual((body["customer"]["status"], body["customer"]["id"]), ("matched", "C001"))
        first = body["order"]["lines"][0]
        self.assertEqual((first["product"]["id"], first["quantity"], first["check"]["base_quantity"], first["check"]["ok"]),
                         ("P001", "100", "100", True))
        self.assertEqual(body["judgement"]["verdict"], "new")
        json.dumps(body)  # 화면에 보낼 수 있는 값만 들어 있다(Decimal·날짜가 문자열)

    def test_same_message_id_twice_is_a_duplicate_with_a_notice(self):
        world = World()
        post(world)
        again = post(world)
        self.assertEqual((again.status, again.body["duplicate"]), (200, True))
        self.assertIn("이미 접수", again.body["notice"])
        self.assertEqual(len(world.requests.all()), 1)

    def test_no_token_or_wrong_role_is_refused_and_nothing_is_saved(self):
        world = World()
        self.assertEqual(post(world, header=None).status, 401)
        for role in (Role.ADMIN, Role.MANAGEMENT):
            self.assertEqual(post(world, role=role).status, 403)
        self.assertEqual(world.requests.all(), [])

    def test_the_uploader_becomes_the_owner_and_another_owner_cannot_upload_the_same_mail(self):
        world = World()
        post(world)
        self.assertEqual(world.requests.get("req-1").owner_id, UID)
        other = dispatch(lambda r: upload(r, deps(world, caller_id="u-someone-else")),
                         request(headers={"Authorization": "Bearer GOOD"}, body=eml()))
        self.assertEqual(other.status, 409)
        self.assertIn("다른 담당자", other.body["error"])
        self.assertNotIn("request", other.body)  # 남의 접수 건 내용은 알리지 않는다
        self.assertEqual(len(world.requests.all()), 1)

    def test_wrong_method_empty_body_and_big_body(self):
        world = World()
        wrong = dispatch(lambda r: upload(r, deps(world)), request("GET", {"Authorization": "Bearer GOOD"}))
        self.assertEqual(wrong.status, 405)
        self.assertEqual(post(world, body=b"").status, 400)
        self.assertEqual(post(world, body=b"x" * 4_500_000).status, 413)

    def test_unreadable_mail_is_422_with_where_cause_and_hint(self):
        world = World()
        response = post(world, body=eml("broken_no_sender.eml"))
        self.assertEqual(response.status, 422)
        self.assertIn("해결", response.body["error"])
        self.assertEqual(world.requests.all(), [])

    def test_mail_with_a_link_or_personal_info_is_422_and_nothing_is_saved(self):
        world = World()
        raw = (b"From: a@sample-restaurant.example\nMessage-ID: <rej-1@sample-restaurant.example>\nSubject: s\n"
               b"Content-Type: text/plain; charset=UTF-8\n\n" + "확인 https://example.test 인증번호 123456".encode())
        response = post(world, body=raw)
        self.assertEqual(response.status, 422)
        self.assertIn("링크 포함", response.body["error"])
        self.assertIn("해결", response.body["error"])
        self.assertNotIn("123456", response.body["error"])
        self.assertEqual(world.requests.all(), [])

    def test_a_registered_customer_may_sign_with_its_own_homepage_but_others_may_not(self):
        world = World()
        accepted = post(world, body=eml("signature_link_order.eml"))  # 보낸 사람이 등록 거래처 C001, 링크는 그 회사 홈페이지
        self.assertEqual(accepted.status, 200)
        self.assertEqual(len(world.requests.all()), 1)
        stranger = (b"From: stranger@gasang-sikdang.example\nMessage-ID: <sig-2@gasang-sikdang.example>\nSubject: s\n"
                    b"Content-Type: text/plain; charset=UTF-8\n\nwww.gasang-sikdang.example")
        refused = post(World(), body=stranger)  # 같은 회사 도메인이어도 등록된 주소가 아니면 링크는 제외한다
        self.assertEqual(refused.status, 422)
        self.assertIn("링크 포함", refused.body["error"])


class CompositionTest(unittest.TestCase):
    def test_missing_settings_are_named_without_values_and_nothing_is_connected(self):
        from vibecoding_project.entrypoints.composition import upload_dependencies
        values = {"NEXT_PUBLIC_SUPABASE_URL": "https://x.supabase.co", "SUPABASE_SERVICE_ROLE_KEY": "sb_secret_SHOULD_NOT_APPEAR"}
        with self.assertRaises(HttpError) as caught:
            upload_dependencies(values.get)
        self.assertEqual(caught.exception.status, 500)
        self.assertIn("NEXT_PUBLIC_SUPABASE_ANON_KEY", caught.exception.message)
        self.assertIn("LLM_MODEL", caught.exception.message)
        self.assertNotIn("SHOULD_NOT_APPEAR", caught.exception.message)

    def test_complete_settings_build_dependencies_without_network(self):
        from vibecoding_project.entrypoints.composition import upload_dependencies
        values = {"NEXT_PUBLIC_SUPABASE_URL": "https://x.supabase.co", "NEXT_PUBLIC_SUPABASE_ANON_KEY": "a",
                  "SUPABASE_SERVICE_ROLE_KEY": "s", "LLM_API_KEY": "k", "LLM_MODEL": "m"}
        self.assertTrue(callable(upload_dependencies(values.get).authenticate))

    def test_gemini_provider_builds_and_unknown_provider_is_named(self):
        from vibecoding_project.entrypoints.composition import chat_dependencies, gmail_process, upload_dependencies
        values = {"NEXT_PUBLIC_SUPABASE_URL": "https://x.supabase.co", "NEXT_PUBLIC_SUPABASE_ANON_KEY": "a",
                  "SUPABASE_SERVICE_ROLE_KEY": "s", "LLM_API_KEY": "k", "LLM_MODEL": "m", "LLM_PROVIDER": "gemini"}
        self.assertTrue(callable(upload_dependencies(values.get).authenticate))
        self.assertTrue(callable(gmail_process(values.get)))
        wrong = {**values, "LLM_PROVIDER": "openai"}
        for build in (upload_dependencies, chat_dependencies, gmail_process):
            with self.assertRaises(HttpError) as caught:
                build(wrong.get)
            self.assertEqual(caught.exception.status, 500)
            self.assertIn("LLM_PROVIDER", caught.exception.message)


if __name__ == "__main__":
    unittest.main()
