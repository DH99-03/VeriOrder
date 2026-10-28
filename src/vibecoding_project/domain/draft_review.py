"""질문 메일 초안 검토 규칙(순수 함수). 모델이 쓴 초안이 거래처에 나가기 전의 첫 걸러내기이고, 발송은 어차피 사람이 승인한다.

숫자(금액·수량·날짜)는 모델이 쓰지 못한다. 호출하는 쪽이 허용한 숫자만 들어갈 수 있다(CLAUDE.md 6-3)."""

import re
from collections.abc import Sequence

from vibecoding_project.domain.chat import DraftText, DraftTopic

MAX_REWRITES = 2  # 검토를 통과하지 못했을 때 다시 쓰는 최대 횟수(spec FR-515)
MIN_BODY_CHARS, MAX_BODY_CHARS = 40, 1500  # 가정: 길이 기준
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_FORBIDDEN = ("확정", "약속드", "보장", "결제 완료", "송금", "계좌")  # 가정: 약속·돈 이야기를 하지 않는다


def review_draft(draft: DraftText, topic: DraftTopic, allowed_numbers: Sequence[str] = ()) -> tuple[str, ...]:
    """고칠 점의 목록. 비어 있으면 통과."""
    problems: list[str] = []
    subject, body = draft.subject.strip(), draft.body.strip()
    whole = subject + "\n" + body
    if not subject:
        problems.append("제목이 비어 있습니다")
    if len(body) < MIN_BODY_CHARS:
        problems.append(f"본문이 너무 짧습니다(최소 {MIN_BODY_CHARS}자)")
    if len(body) > MAX_BODY_CHARS:
        problems.append(f"본문이 너무 깁니다(최대 {MAX_BODY_CHARS}자)")
    if "안녕하세요" not in body:
        problems.append("인사('안녕하세요')로 시작해야 합니다")
    if "감사" not in body:
        problems.append("감사 인사로 맺어야 합니다")
    if topic.product_name and topic.product_name not in body:
        problems.append(f"품목 '{topic.product_name}'을(를) 언급해야 합니다")
    allowed = {text.strip() for text in allowed_numbers}
    for number in _NUMBER.findall(whole):
        if number.rstrip(",.") not in allowed:
            problems.append(f"숫자 '{number}'는 쓸 수 없습니다(금액·수량·날짜는 저장된 값만)")
            break
    for word in _FORBIDDEN:
        if word in whole:
            problems.append(f"'{word}' 같은 약속·금전 표현은 쓸 수 없습니다")
            break
    if "http" in body.lower() or "www." in body.lower():
        problems.append("링크를 넣을 수 없습니다")
    return tuple(problems)
