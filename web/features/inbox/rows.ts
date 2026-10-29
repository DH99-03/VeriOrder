import { formatReceivedAt, needsAttention, rowIcon, type InboxItem } from "../../domain/inbox";
import type { AiStage, RequestStatus } from "../../domain/requestLabels";
import { approvalBlockers, riskMessage, type ReviewDetail } from "../../domain/review";
import type { CustomerInfo } from "../../data/mockCustomers";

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
  read: boolean; // AI가 읽었는데 품목이 없는 경우와 아직 안 읽은 경우를 가른다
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
  customerInfo: CustomerInfo | null; // 거래처를 알아본 건의 연락 정보(발신 이메일·배송지·주문 형식·통화)
  senderAddress: string | null; // 실제로 보낸 주소. 거래처에 등록된 대표 주소와 다를 수 있다
  priceNote: string; // 단가 확인 한 줄(예: 단가 18% 높음)
  body: string | null; // 메일 본문 앞부분. 오른쪽 패널에 추출값이 없을 때 원문으로 보인다
};

const JUDGEMENT_LABEL = { new: "신규", revision: "수정", duplicate: "중복" } as const;
// DB 건은 판정과 단가 검증이 저장되지 않아 "확인할 것이 없다"고 말할 근거가 없다.
const NO_STORED_BASIS = "저장된 판정 근거가 없어요. 원문과 정리 결과를 직접 비교해 주세요";

function expandOf(detail: ReviewDetail | null, item: InboxItem): ExpandView | null {
  if (!detail) return null;
  const only = detail.lines.length === 1 ? detail.lines[0] : null;
  const blockers = approvalBlockers(detail);
  const unitOnly = !!only && !!only.productName.value && !!only.quantity.value && !only.unit.value && blockers.length === 1;
  return {
    body: detail.chunks.filter((c) => c.kind !== "header").map((c) => c.text).join(" "),
    why: item.reason ? `${item.reason}${only?.unitSuggestion ? ` · ${only.unitSuggestion.basis}` : ""}` : (item.judgement?.basis ?? (detail.verdict.kind === "unknown" ? NO_STORED_BASIS : "확인할 것이 없어요")),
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

// 단가 확인: 위험하면 편차를, 비교 못 한 줄이 있으면 그렇다고, 아니면 범위 안이라고 한 줄로 알린다.
function priceNoteOf(detail: ReviewDetail | null): string {
  if (!detail) return "";
  const risk = riskMessage(detail);
  if (risk) return risk;
  return detail.lines.some((l) => l.check.level === "unknown") ? "비교하지 못함" : "범위 안";
}

export function buildRows(
  items: readonly InboxItem[],
  detailOf: (id: string) => ReviewDetail | null,
  customerOf: (name: string | null) => CustomerInfo | null = () => null,
): RowView[] {
  return items.map((item) => ({
    id: item.id,
    customer: item.customerName,
    subject: item.subject,
    product: item.line ? `${item.line.product ?? ""}${item.line.more > 0 ? ` 외 ${item.line.more}건` : ""}` : "",
    read: item.read ?? item.line !== null,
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
    customerInfo: customerOf(item.customerName),
    senderAddress: item.sender.includes("@") ? item.sender : null, // 시험 자료의 sender는 주소가 아니라 이름이다
    priceNote: priceNoteOf(detailOf(item.id)),
    body: item.bodyText ?? null,
  }));
}

// 읽은 품목이 없을 때 목록에 보일 글. 아직 안 읽었으면 "추출 전", 읽었는데 품목이 없으면 "품목 없음".
export const productPlaceholder = (row: Pick<RowView, "read">) => (row.read ? "품목 없음" : "추출 전");
