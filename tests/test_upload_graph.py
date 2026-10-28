import unittest

from tests.test_entrypoints import UID, eml, request
from tests.test_workflow import NORMAL, ScriptedModel, World
from vibecoding_project.adapters.graphs.mail_graph import MailGraph
from vibecoding_project.domain.roles import Role
from vibecoding_project.entrypoints.auth import AuthError, Caller
from vibecoding_project.entrypoints.http import dispatch
from vibecoding_project.entrypoints.upload import UploadDependencies, direct_handle, upload


def graph_handle(ctx, raw, now, owner_id):
    result = MailGraph(ctx).handle(raw, now=now, owner_id=owner_id)
    return result.result, result.steps


def post(world, handle):
    from tests.test_entrypoints import NOW

    def authenticate(header):
        if header != "Bearer GOOD":
            raise AuthError(401, "로그인이 필요합니다")
        return Caller(UID, Role.GENERAL, "GOOD")

    deps = UploadDependencies(authenticate, lambda: world.context(ScriptedModel(NORMAL)), lambda: NOW, handle)
    return dispatch(lambda r: upload(r, deps), request(headers={"Authorization": "Bearer GOOD"}, body=eml()))


class UploadWithGraphTest(unittest.TestCase):
    def test_the_response_is_the_same_as_the_direct_flow_plus_a_trace(self):
        direct, graph = post(World(), direct_handle), post(World(), graph_handle)
        self.assertEqual((direct.status, graph.status), (200, 200))
        self.assertNotIn("trace", direct.body)
        self.assertEqual({k: v for k, v in graph.body.items() if k != "trace"}, direct.body)
        self.assertEqual([s["name"] for s in graph.body["trace"]],
                         ["intake", "process", "match", "validate", "judge", "review", "draft", "finalize"])
        self.assertEqual(set(graph.body["trace"][0]), {"name", "started_at", "duration_ms", "summary"})

    def test_the_default_dependencies_use_the_direct_flow(self):
        deps = UploadDependencies(lambda h: None, lambda: None, lambda: None)
        self.assertIs(deps.handle, direct_handle)

    def test_composition_picks_the_graph_only_when_asked(self):
        from vibecoding_project.entrypoints.composition import upload_dependencies

        base = {"NEXT_PUBLIC_SUPABASE_URL": "https://x.supabase.co", "NEXT_PUBLIC_SUPABASE_ANON_KEY": "a",
                "SUPABASE_SERVICE_ROLE_KEY": "s", "LLM_API_KEY": "k", "LLM_MODEL": "m"}
        self.assertIs(upload_dependencies(base.get).handle, direct_handle)
        self.assertIsNot(upload_dependencies({**base, "MAIL_GRAPH": "1"}.get).handle, direct_handle)
        self.assertIs(upload_dependencies({**base, "MAIL_GRAPH": "0"}.get).handle, direct_handle)


if __name__ == "__main__":
    unittest.main()
