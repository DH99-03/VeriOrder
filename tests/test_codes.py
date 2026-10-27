import unittest

from vibecoding_project.domain.request import AiStage, RequestStatus
from vibecoding_project.domain.roles import Role


class CodesMatchErdTest(unittest.TestCase):
    """DB(ERD)에 저장되는 값은 도메인 enum 값과 같아야 한다. 한국어는 label로만 쓴다."""

    def test_request_status_values_are_erd_codes(self):
        self.assertEqual(
            {status.name: status.value for status in RequestStatus},
            {
                "APPLIED": "requested",
                "APPROVED": "approved",
                "REJECTED": "rejected",
                "PROCESSING": "processing",
                "COMPLETED": "done",
            },
        )

    def test_ai_stage_values_are_erd_codes(self):
        self.assertEqual(
            {stage.name: stage.value for stage in AiStage},
            {
                "CLASSIFIED": "classified",
                "EXTRACTED": "extracted",
                "NEEDS_REVIEW": "needs_review",
                "WAITING_FOR_ANSWER": "awaiting_reply",
            },
        )

    def test_role_values_are_erd_codes(self):
        self.assertEqual(
            {role.name: role.value for role in Role},
            {"GENERAL": "general", "ADMIN": "admin", "MANAGEMENT": "executive", "SYSTEM": "system"},
        )

    def test_labels_are_korean_screen_words(self):
        self.assertEqual(RequestStatus.APPLIED.label, "신청")
        self.assertEqual(RequestStatus.PROCESSING.label, "처리 중")
        self.assertEqual(RequestStatus.COMPLETED.label, "완료")
        self.assertEqual(AiStage.NEEDS_REVIEW.label, "확인 필요")
        self.assertEqual(Role.GENERAL.label, "일반")
        self.assertEqual(Role.MANAGEMENT.label, "경영")

    def test_every_member_has_a_label(self):
        for enum in (RequestStatus, AiStage, Role):
            for member in enum:
                self.assertTrue(member.label)

    def test_stored_code_converts_back_to_member(self):
        self.assertIs(RequestStatus("done"), RequestStatus.COMPLETED)
        self.assertIs(Role("executive"), Role.MANAGEMENT)


if __name__ == "__main__":
    unittest.main()
