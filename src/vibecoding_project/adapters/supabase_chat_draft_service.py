from vibecoding_project.adapters.graphs.draft_graph import DraftGraph
from vibecoding_project.adapters.supabase_rest import SupabaseRest
from vibecoding_project.domain.chat import DraftResult, DraftTopic
from vibecoding_project.domain.chat_ports import DraftComposer


class SupabaseChatDraftService:
    """챗봇의 초안 요청을 처리한다: 본인 접수 건 확인 → 초안 그래프(작성·검토·재작성) → 초안 글을 돌려준다.

    접수 건은 **로그인한 사용자의 토큰**으로 읽어 본인 것만 보이게 한다(남의 접수 건이면 KeyError). **DB에 쓰지 않고 발송도 하지 않는다.**
    담당자가 채팅 창에서 "저장"을 누르면 그때 /api/outbound_save가 보낼 메일함에 올린다."""

    def __init__(self, rest_as_user: SupabaseRest, composer: DraftComposer) -> None:
        self._rest, self._graph = rest_as_user, DraftGraph(composer)

    def create(self, request_id: str, topic: DraftTopic) -> DraftResult:
        if not self._rest.select("requests", select="id", id=f"eq.{request_id}"):
            raise KeyError(request_id)
        outcome = self._graph.run(topic)  # 숫자는 허용하지 않는다(allowed_numbers 없음)
        return DraftResult(request_id, outcome.draft.subject, outcome.draft.body, outcome.problems)
