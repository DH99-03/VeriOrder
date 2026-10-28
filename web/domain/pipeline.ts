import { REQUEST_STATUS_LABEL, type RequestStatus } from "./requestLabels.ts";

// 접수함 위쪽 단계 막대: 요청 상태 5개 중 정해진 순서로 가는 4개(신청 → 승인 → 처리 중 → 완료)를 칸으로, 반려는 따로 센다.
// 평균 소요일 같은 값은 계산할 데이터가 없어 만들지 않는다.
export const PIPELINE: readonly RequestStatus[] = ["requested", "approved", "processing", "done"];

export type PipelineStage = { status: RequestStatus; label: string; count: number; pct: number };

export function pipelineStages(items: readonly { status: RequestStatus }[]): PipelineStage[] {
  const total = items.length;
  return PIPELINE.map((status) => {
    const count = items.filter((i) => i.status === status).length;
    return { status, label: REQUEST_STATUS_LABEL[status], count, pct: total === 0 ? 0 : Math.round((count / total) * 100) };
  });
}

export const rejectedCount = (items: readonly { status: RequestStatus }[]) => items.filter((i) => i.status === "rejected").length;
