from dataclasses import dataclass
from enum import Enum


class Role(str, Enum):
    GENERAL = "일반"  # 영업지원팀: 업로드·확인·등록 승인·반려·발송 승인
    ADMIN = "관리자"  # 서비스 개발자: 회원·역할 변경, 집계·요청 기록 확인. 승인은 못 한다
    MANAGEMENT = "경영"  # 읽기 전용: 분석 화면만
    SYSTEM = "시스템"  # 자동 처리(접수, 등록 API 호출)


@dataclass(frozen=True)
class Actor:
    user_id: str
    role: Role
