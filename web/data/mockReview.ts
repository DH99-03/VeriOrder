import type { Chunk, Field, ReviewDetail, ReviewLine } from "../domain/review";
import type { RequestStatus } from "../domain/requestLabels";
import { getInboxItems, setInboxStatus } from "./mockInbox";
import { createOrder, reviseOrder } from "./mockOrders";

// 가상(시험 자료). fixtures/mail의 주문 메일 문장을 줄여 옮겼다. 실제 추출 결과가 아니다.
const body = (n: number) => ({ kind: "body" as const, location: `${n}번째 문장` });
const at = (n: number): Field["evidence"] => body(n);
const f = (value: string | null, n?: number, ambiguous = false): Field => ({
  value,
  evidence: value !== null && n ? at(n) : null,
  ambiguous,
});
const line = (p: Field, q: Field, u: Field, price: Field, check: ReviewLine["check"]): ReviewLine => ({
  productName: p,
  quantity: q,
  unit: u,
  unitPrice: price,
  check,
});
const none = f(null);

const normalChunks: Chunk[] = [
  { kind: "header", location: "From", text: "가상식당 구매팀 <purchase@sample-restaurant.example>" },
  { ...body(1), text: "발주번호는 PO-2026-0511입니다." },
  { ...body(2), text: "납품지는 서울 본점이고 희망 납기는 5월 14일입니다." },
  { ...body(3), text: "양파 50kg 2박스, 단가 1,200원/kg 입니다." },
  { ...body(4), text: "대파 10kg 1박스, 단가 2,500원/kg 입니다." },
];

const UNKNOWNS = ["등급·산지·규격 차이", "수량 할인·계약 조건"];

function seed(): Record<string, ReviewDetail> {
  return {
    "sample-1": {
      itemId: "sample-1",
      customerName: "가상식당",
      header: { poNumber: f("PO-2026-0511", 1), shipTo: f("서울 본점", 2), desiredDate: f("5월 14일", 2) },
      chunks: normalChunks,
      lines: [
        line(f("양파", 3), f("50", 3), f("kg", 3), f("1,200", 3), { level: "ok", message: "단가 1,200원은 계약 단가 허용 범위(±10%) 안입니다. 코드가 계산했습니다." }),
        line(f("대파", 4), f("10", 4), f("kg", 4), f("2,500", 4), { level: "ok", message: "단가 2,500원은 계약 단가 허용 범위(±10%) 안입니다. 코드가 계산했습니다." }),
      ],
      verdict: { kind: "new" },
      unknowns: UNKNOWNS,
    },
    "sample-2": {
      itemId: "sample-2",
      customerName: "가상식당",
      header: { poNumber: none, shipTo: none, desiredDate: none },
      chunks: [
        { kind: "header", location: "From", text: "가상식당 구매팀 <purchase@sample-restaurant.example>" },
        { ...body(1), text: "안녕하세요. 급하게 주문 드립니다." },
        { ...body(2), text: "양파 10 부탁드립니다." },
        { ...body(3), text: "대파도 같이 보내 주세요." },
      ],
      lines: [
        line(f("양파", 2), f("10", 2), none, none, { level: "unknown", message: "단위가 없어 검증하지 못했습니다. 단위를 자동으로 채우지 않았습니다." }),
        line(f("대파", 3), none, none, none, { level: "unknown", message: "수량과 단위가 없어 검증하지 못했습니다." }),
      ],
      verdict: { kind: "new" },
      unknowns: ["원문에 없는 단위·수량(추측하지 않음)", ...UNKNOWNS],
    },
    "sample-7": {
      itemId: "sample-7",
      customerName: "가상식당",
      header: { poNumber: f("PO-2026-0511", 1), shipTo: none, desiredDate: none },
      chunks: [
        { kind: "header", location: "From", text: "가상식당 구매팀 <purchase@sample-restaurant.example>" },
        { ...body(1), text: "앞서 보낸 주문(PO-2026-0511)에서 양파 수량을 바꿔 주세요." },
        { ...body(2), text: "양파 50kg 3박스로 변경합니다. 나머지는 그대로입니다." },
      ],
      lines: [line(f("양파", 2), f("3", 2), f("박스(50kg)", 2), none, { level: "ok", message: "단가는 원문에 없어 이전 값을 그대로 둡니다." })],
      verdict: {
        kind: "revision",
        orderNo: "ORD-샘플-0006",
        before: [{ productName: "양파", quantity: "2", unit: "박스(50kg)", unitPrice: "1,200" }],
      },
      unknowns: ["수정 판정은 회신 헤더와 발주번호가 일치할 때만 확정됩니다", ...UNKNOWNS],
    },
  };
}

export type HistoryEvent = { at: string; from: RequestStatus | null; to: RequestStatus; actor: string; note: string };

type Store = { __review?: Record<string, ReviewDetail>; __events?: Record<string, HistoryEvent[]> };
// shortcut: 서버 메모리 저장소다. 요청 기록은 추가만 하고(수정·삭제 함수가 없다) DB 연결 때 요청 기록 표로 바꾼다.
const store = globalThis as unknown as Store;

export const getReview = (itemId: string): ReviewDetail | null => (store.__review ??= seed())[itemId] ?? null;

export function getHistory(itemId: string): HistoryEvent[] {
  store.__events ??= {};
  const item = getInboxItems().find((i) => i.id === itemId);
  store.__events[itemId] ??= item
    ? [{ at: item.receivedAt, from: null, to: "requested", actor: "시스템", note: "메일 접수" }]
    : [];
  return store.__events[itemId];
}

const addEvent = (itemId: string, event: Omit<HistoryEvent, "at">) =>
  getHistory(itemId).push({ at: new Date().toISOString(), ...event });

export type DecisionResult = "approved" | "rejected" | "closed";

// 승인: 신청 → 승인(일반) → 처리 중(시스템) → 완료(시스템, 주문 번호). 주문 등록은 흉내만 낸다.
export function approve(itemId: string, edits: ReviewDetail["lines"]): DecisionResult {
  const item = getInboxItems().find((i) => i.id === itemId);
  const detail = getReview(itemId);
  if (!item || !detail || item.status !== "requested") return "closed";
  detail.lines = edits;
  addEvent(itemId, { from: "requested", to: "approved", actor: "일반(담당자)", note: "원문을 확인하고 등록을 승인함" });
  addEvent(itemId, { from: "approved", to: "processing", actor: "시스템", note: "주문 등록 시작" });
  const orderNo =
    detail.verdict.kind === "revision"
      ? (reviseOrder(detail.verdict.orderNo, itemId, edits) ?? detail.verdict.orderNo)
      : createOrder(itemId, detail.customerName ?? "", detail.header.poNumber.value, edits);
  addEvent(itemId, { from: "processing", to: "done", actor: "시스템", note: `주문 번호 ${orderNo} (시험 자료, 실제 등록 아님)` });
  setInboxStatus(itemId, "done");
  return "approved";
}

export function reject(itemId: string, reason: string): DecisionResult {
  const item = getInboxItems().find((i) => i.id === itemId);
  if (!item || item.status !== "requested") return "closed";
  addEvent(itemId, { from: "requested", to: "rejected", actor: "일반(담당자)", note: `반려 사유: ${reason}` });
  setInboxStatus(itemId, "rejected");
  return "rejected";
}
