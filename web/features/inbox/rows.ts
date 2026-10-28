import { formatReceivedAt, needsAttention, rowIcon, type InboxItem } from "../../domain/inbox";
import type { AiStage, RequestStatus } from "../../domain/requestLabels";
import { approvalBlockers, riskMessage, type ReviewDetail } from "../../domain/review";

// 표 한 줄에 필요한 값만 서버에서 골라 화면(클라이언트)으로 넘긴다.
export type ExpandView = {
  body: string;
  why: string;
  unknown: string;
  simple: boolean; // 단위만 비어 있는 단순한 건은 인라인에서 끝낸다. 복잡한 건은 "자세히 보기"로 연다(첨부, 수정 메일, 위험 건 등).
  unitSuggestion: { unit: string; basis: string } | null;
  lines: { productName: string; quantity: string; unit: string; unitPrice: string }[];
};

export type RowView = {
  id: string;
  customer: string | null;
  subject: string;
  product: string;
  quantity: string;
  unit: string | null;
  status: RequestStatus;
  stage: AiStage;
  icon: string;
  reason: string | null;
  judgement: { label: string; basis: string; low: boolean } | null;
  need: boolean;
  time: string;
  source: string;
  format: string;
  expand: ExpandView | null;
};

const JUDGEMENT_LABEL = { new: "신규", revision: "수정", duplicate: "중복" } as const;

function expandOf(detail: ReviewDetail | null, item: InboxItem): ExpandView | null {
  if (!detail) return null;
  const only = detail.lines.length === 1 ? detail.lines[0] : null;
  const blockers = approvalBlockers(detail);
  const unitOnly = !!only && !!only.productName.value && !!only.quantity.value && !only.unit.value && blockers.length === 1;
  return {
    body: detail.chunks.filter((c) => c.kind !== "header").map((c) => c.text).join(" "),
    why: item.reason ? `${item.reason}${only?.unitSuggestion ? ` · ${only.unitSuggestion.basis}` : ""}` : (item.judgement?.basis ?? "확인할 것이 없어요"),
    unknown: detail.unknowns.join(", "),
    simple: unitOnly && detail.verdict.kind === "new" && !riskMessage(detail),
    unitSuggestion: only?.unitSuggestion ?? null,
    lines: detail.lines.map((l) => ({
      productName: l.productName.value ?? "",
      quantity: l.quantity.value ?? "",
      unit: l.unit.value ?? "",
      unitPrice: l.unitPrice.value ?? "",
    })),
  };
}

export function buildRows(items: readonly InboxItem[], detailOf: (id: string) => ReviewDetail | null): RowView[] {
  return items.map((item) => ({
    id: item.id,
    customer: item.customerName,
    subject: item.subject,
    product: item.line ? `${item.line.product ?? ""}${item.line.more > 0 ? ` 외 ${item.line.more}건` : ""}` : "",
    quantity: item.line?.quantity ?? "",
    unit: item.line ? item.line.unit : null,
    status: item.status,
    stage: item.stage,
    icon: rowIcon(item),
    reason: item.reason,
    // 판정 칩은 수정·중복이거나 확신이 낮을 때만 보인다(신규는 조용히 둔다).
    judgement:
      item.judgement && (item.judgement.kind !== "new" || item.judgement.low)
        ? { label: JUDGEMENT_LABEL[item.judgement.kind], basis: item.judgement.basis, low: item.judgement.low }
        : null,
    need: needsAttention(item) && item.status === "requested",
    time: formatReceivedAt(item.receivedAt),
    source: item.source === "gmail" ? "Gmail" : "업로드",
    format: item.format,
    expand: expandOf(detailOf(item.id), item),
  }));
}
