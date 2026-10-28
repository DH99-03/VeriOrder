import { AI_STAGE_LABEL, REQUEST_STATUS_LABEL, type AiStage, type RequestStatus } from "../domain/requestLabels";

// 요청 상태와 AI 단계는 이름("요청"/"AI")과 색이 다른 별도 칩이다(CLAUDE.md 6-2). 색만으로 구분하지 않는다.
export const StatusChip = ({ status }: { status: RequestStatus }) => (
  <span className="chip chip-status">요청 · {REQUEST_STATUS_LABEL[status]}</span>
);

export const StageChip = ({ stage }: { stage: AiStage }) => (
  <span className="chip chip-ai">AI · {AI_STAGE_LABEL[stage]}</span>
);
