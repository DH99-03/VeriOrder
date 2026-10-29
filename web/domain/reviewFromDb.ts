import type { RequestStatus } from "./requestLabels.ts";
import { splitSentences } from "./sentences.ts";
import { evidenceKey, type Chunk, type Evidence, type EvidenceKind, type Field, type ReviewDetail, type ReviewLine } from "./review.ts";

// DB에 저장된 값(메일 본문, 추출 결과 JSON) → 확인 화면(S-03) 모양(ReviewDetail). 화면은 ReviewDetail만 알고 DB 모양을 모른다.
export type ReviewSource = {
  id: string;
  senderAddress: string;
  bodyText: string;
  customerName: string | null;
  rawJson: unknown; // 가장 최근에 성공한 추출 결과(없으면 null)
};

const KINDS: readonly EvidenceKind[] = ["header", "body", "xlsx", "pdf"];
const UNKNOWNS = ["등급·산지·규격 차이", "수량 할인·계약 조건"];
const NO_CHECK = "검증 결과는 저장되어 있지 않아 여기서는 보이지 않아요. 승인하면 서버가 단위 환산과 단가 검증을 다시 하고 결과를 기록해요.";
const NO_ATTACHMENT_TEXT = "첨부 파일에서 읽은 값이에요. 첨부 원문 글자는 저장되어 있지 않아요.";
// 접수함은 본문 앞부분만 받아 오므로 뒤쪽 문장을 가리키는 근거가 여기 없을 수 있다. 첨부라고 잘못 말하지 않는다.
const BODY_NOT_SHOWN_TEXT = "여기 보이는 원문에서 이 문장을 찾지 못했어요. 메일 원문 전체를 확인해 주세요.";

const asText = (value: unknown): string | null => (typeof value === "string" && value.trim() !== "" ? value : null);

// 추출 칸 {value, source: {kind, location} | null, ambiguous}를 화면 칸으로. 모양이 이상하면 "없음"으로 본다.
export function fieldOf(raw: unknown): Field {
  const r = (raw ?? {}) as { value?: unknown; source?: { kind?: unknown; location?: unknown } | null; ambiguous?: unknown };
  const value = asText(r.value);
  const kind = r.source?.kind as EvidenceKind;
  const location = asText(r.source?.location);
  const evidence: Evidence | null = value !== null && KINDS.includes(kind) && location !== null ? { kind, location } : null;
  return { value, evidence, ambiguous: r.ambiguous === true };
}

export function toReviewDetail(src: ReviewSource): ReviewDetail {
  const raw = (src.rawJson ?? {}) as Record<string, unknown>;
  const header = { poNumber: fieldOf(raw.po_number), shipTo: fieldOf(raw.ship_to), desiredDate: fieldOf(raw.desired_date) };
  const lines: ReviewLine[] = (Array.isArray(raw.lines) ? raw.lines : []).map((line: Record<string, unknown>) => ({
    productName: fieldOf(line?.product_name),
    quantity: fieldOf(line?.quantity),
    unit: fieldOf(line?.unit),
    unitPrice: fieldOf(line?.unit_price),
    check: { level: "unknown" as const, message: NO_CHECK },
  }));

  const chunks: Chunk[] = [
    { kind: "header", location: "From", text: src.senderAddress },
    ...splitSentences(src.bodyText).map((s) => ({ kind: "body" as const, location: `${s.index}번째 문장`, text: s.text })),
  ];
  const known = new Set(chunks.map(evidenceKey));
  const fields = [...Object.values(header), ...lines.flatMap((l) => [l.productName, l.quantity, l.unit, l.unitPrice])];
  for (const field of fields) {
    const e = field.evidence;
    if (e && !known.has(evidenceKey(e))) {
      known.add(evidenceKey(e));
      chunks.push({ ...e, text: e.kind === "body" ? BODY_NOT_SHOWN_TEXT : NO_ATTACHMENT_TEXT }); // 첨부(엑셀·PDF) 근거는 위치만 알고 글자는 저장되지 않는다
    }
  }

  return {
    itemId: src.id,
    customerName: src.customerName,
    senderAddress: src.customerName === null ? src.senderAddress : undefined,
    header,
    chunks,
    lines,
    verdict: { kind: "unknown" }, // shortcut: 신규·수정·중복 판정은 저장되지 않는다. 저장 칸이 생기면 그것을 읽는다.
    unknowns: UNKNOWNS,
  };
}

// 처리 기록(request_events) → 화면 한 줄. 기록은 추가만 되므로 읽기만 한다.
export type DbEvent = { created_at: string; from_status: RequestStatus | null; to_status: RequestStatus; actor_role: string; reason: string | null };
export type HistoryEntry = { at: string; from: RequestStatus | null; to: RequestStatus; actor: string; note: string };
const ACTOR: Record<string, string> = { general: "일반(담당자)", admin: "관리자", executive: "경영", system: "시스템" };

export function toHistory(rows: readonly DbEvent[]): HistoryEntry[] {
  return [...rows]
    .sort((a, b) => a.created_at.localeCompare(b.created_at))
    .map((r) => ({
      at: r.created_at,
      from: r.from_status,
      to: r.to_status,
      actor: ACTOR[r.actor_role] ?? "시스템",
      note: r.reason?.trim() || (r.from_status === null ? "메일 접수" : "상태 변경"),
    }));
}
