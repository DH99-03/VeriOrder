from dataclasses import dataclass
from enum import Enum


class Role(str, Enum):
    """값은 ERD의 코드(profiles.role)다. 한국어는 label로만 쓴다. SYSTEM은 DB에 사람으로 저장하지 않는다(actor_id가 null)."""

    GENERAL = "general"  # 영업지원팀: 업로드·확인·등록 승인·반려·발송 승인
    ADMIN = "admin"  # 서비스 개발자: 회원·역할 변경, 집계·요청 기록 확인. 승인은 못 한다
    MANAGEMENT = "executive"  # 경영, 읽기 전용: 분석 화면만
    SYSTEM = "system"  # 자동 처리(접수, 등록 API 호출)

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    Role.GENERAL: "일반",
    Role.ADMIN: "관리자",
    Role.MANAGEMENT: "경영",
    Role.SYSTEM: "시스템",
}


@dataclass(frozen=True)
class Actor:
    user_id: str
    role: Role
