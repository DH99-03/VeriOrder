from collections.abc import Callable
from uuid import uuid4

from vibecoding_project.adapters.graphs.draft_graph import DraftGraph
from vibecoding_project.adapters.supabase_rest import SupabaseRest
from vibecoding_project.domain.chat import DraftResult, DraftTopic
from vibecoding_project.domain.chat_ports import DraftComposer
from vibecoding_project.domain.outbound import OutboundKind, queue_draft
from vibecoding_project.domain.outbound_repository import OutboundRepository


class SupabaseChatDraftService:
    """챗봇의 초안 요청을 처리한다: 본인 접수 건 확인 → 초안 그래프(작성·검토·재작성) → 승인 대기함(pending)에 올리기.

    접수 건은 **로그인한 사용자의 토큰**으로 읽어 본인 것만 보이게 한다(남의 접수 건이면 KeyError). 챗봇 경로에서 DB에 쓰는 것은
    이 초안 한 줄(승인 대기, created_by='chatbot')뿐이고 발송은 하지 않는다. 쓰기는 기존 승인 대기함 규칙(queue_draft)을 따른다."""

    def __init__(self, rest_as_user: SupabaseRest, outbound: OutboundRepository, composer: DraftComposer,
                 new_id: Callable[[], str] = lambda: str(uuid4())) -> None:
        self._rest, self._outbound, self._graph, self._new_id = rest_as_user, outbound, DraftGraph(composer), new_id

    def create(self, request_id: str, topic: DraftTopic) -> DraftResult:
        rows = self._rest.select("requests", select="id,mail_messages(from_address)", id=f"eq.{request_id}")
        if not rows:
            raise KeyError(request_id)
        outcome = self._graph.run(topic)  # 숫자는 허용하지 않는다(allowed_numbers 없음)
        mail = queue_draft(self._outbound, request_id=request_id, kind=OutboundKind.QUESTION,
                           to_address=rows[0]["mail_messages"]["from_address"], subject=outcome.draft.subject,
                           body=outcome.draft.body, created_by="chatbot", new_id=self._new_id)
        return DraftResult(mail.outbound_id, mail.subject, outcome.problems)
