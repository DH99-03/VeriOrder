// 상태는 영어 코드로 저장하고 화면에서 한국어로 보인다(ERD 4-3). 요청 상태와 AI 단계는 별도 칩이다(CLAUDE.md 6-2).
export const REQUEST_STATUS_LABEL = {
  requested: "신청",
  approved: "승인",
  rejected: "반려",
  processing: "처리 중",
  done: "완료",
} as const;

export const AI_STAGE_LABEL = {
  classified: "분류됨",
  extracted: "추출됨",
  needs_review: "확인 필요",
  awaiting_reply: "보완 질문 대기",
} as const;

export type RequestStatus = keyof typeof REQUEST_STATUS_LABEL;
export type AiStage = keyof typeof AI_STAGE_LABEL;
