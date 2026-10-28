import { AI_STAGE_LABEL, REQUEST_STATUS_LABEL, type AiStage, type RequestStatus } from "../domain/requestLabels";

// 요청 상태는 글자와 아이콘으로 구분하고(색에만 의존하지 않음), AI 단계는 점 + 글자의 보조 표시로 따로 보인다(CLAUDE.md 6-2).
const STATUS_ICON: Record<RequestStatus, string> = { requested: "◷", approved: "✓", processing: "⟳", done: "✓", rejected: "✕" };

export const StatusChip = ({ status }: { status: RequestStatus }) => (
  <span className={`st st-${status}`}>
    <span aria-hidden="true">{STATUS_ICON[status]}</span>
    {REQUEST_STATUS_LABEL[status]}
  </span>
);

export const StageChip = ({ stage }: { stage: AiStage }) => (
  <span className={`ai ai-${stage}`}>AI · {AI_STAGE_LABEL[stage]}</span>
);
