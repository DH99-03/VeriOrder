import { acceptUpload, type InboxItem, type ParsedMail, type UploadOutcome } from "../domain/inbox";

const HOUR = 3_600_000;

// 가상(시험 자료). 거래처 이름은 fixtures/catalog와 같다. 시안의 상태 조합(확인 필요, 수정, 보완 질문 대기, 완료, 판정 확신 낮음, 거래처 미식별)이 골고루 보이게 만들었다.
function seed(now: number): InboxItem[] {
  const at = (hoursAgo: number) => new Date(now - hoursAgo * HOUR).toISOString();
  type Part = Omit<InboxItem, "id" | "messageId" | "source" | "line" | "judgement" | "reason"> &
    Partial<Pick<InboxItem, "line" | "judgement" | "reason">>;
  const make = (n: number, part: Part): InboxItem => ({
    id: `sample-${n}`,
    messageId: `sample-${n}@sample.example`,
    source: n % 2 === 0 ? "gmail" : "upload",
    line: null,
    judgement: null,
    reason: null,
    ...part,
  });
  const line = (product: string, quantity: string | null, unit: string | null, more = 0) => ({ product, quantity, unit, more });
  const base = { sender: "가상식당 구매팀", customerName: "가상식당", format: "본문" as const };
  return [
    make(1, { ...base, subject: "5월 3주차 주문 드립니다", status: "requested", stage: "extracted", receivedAt: at(1), line: line("양파", "50", "kg", 1), judgement: { kind: "new", basis: "열린 주문 없음", low: false } }),
    make(2, { ...base, subject: "급한 주문입니다", status: "requested", stage: "needs_review", receivedAt: at(2), line: line("양파", "10", null, 1), reason: "단위 누락", judgement: { kind: "new", basis: "열린 주문 없음", low: false } }),
    make(3, { subject: "급식 주문서 첨부드립니다", sender: "가상급식센터", customerName: "가상급식센터", format: "엑셀 첨부", status: "requested", stage: "awaiting_reply", receivedAt: at(5), line: line("당근", "30", "kg", 2) }),
    make(4, { subject: "Order list (USD)", sender: "Gasang Import", customerName: "가상수입식품", format: "PDF 첨부", status: "approved", stage: "extracted", receivedAt: at(26), line: line("마늘", "80", "kg") }),
    make(5, { subject: "문의드립니다", sender: "unknown@sample.example", customerName: null, format: "본문", status: "rejected", stage: "classified", receivedAt: at(50) }),
    make(6, { ...base, subject: "5월 2주차 주문", status: "done", stage: "extracted", receivedAt: at(74), line: line("양파", "2", "박스", 1) }),
    make(7, { ...base, subject: "Re: 5월 3주차 주문 드립니다", status: "requested", stage: "extracted", receivedAt: at(0.5), line: line("양파", "3", "박스(50kg)"), judgement: { kind: "revision", basis: "발주번호 일치", low: false } }),
    make(8, { ...base, subject: "감자 50kg 주문합니다", status: "requested", stage: "needs_review", receivedAt: at(3), line: line("감자", "50", "kg"), reason: "단가 18% 높음", judgement: { kind: "new", basis: "열린 주문 없음", low: false } }),
    make(9, { subject: "감자 보내 주세요", sender: "buy@unknown.example", customerName: null, format: "본문", status: "requested", stage: "needs_review", receivedAt: at(4), line: line("감자", "30", "kg"), reason: "거래처 미식별" }),
    make(11, { ...base, subject: "양파 주문 부탁드립니다", status: "requested", stage: "needs_review", receivedAt: at(1.5), line: line("양파", "10", null), reason: "단위 누락", judgement: { kind: "new", basis: "열린 주문 없음", low: false } }),
    make(10, { ...base, subject: "5월 4주차 주문 다시 보냅니다", status: "requested", stage: "needs_review", receivedAt: at(6), line: line("양파", "20", "kg"), reason: "판정을 확인하세요", judgement: { kind: "new", basis: "발주번호 불일치, 품목 72% 비슷", low: true } }),
  ];
}

// shortcut: 서버를 켜 둔 동안만 기억하는 메모리 저장소이고 사용자 구분이 없다(역할 하나가 한 접수함). DB 연결 때 사용자별 조회로 바꾼다.
const store = globalThis as unknown as { __inbox?: InboxItem[] };

export function getInboxItems(): InboxItem[] {
  store.__inbox ??= seed(Date.now());
  return store.__inbox;
}

// 결정이 나면 "확인 필요" 표시와 이유를 걷는다. 안 걷으면 완료 건이 목록 맨 위에 확인 필요로 남는다.
export function setInboxStatus(id: string, status: InboxItem["status"], line?: InboxItem["line"]) {
  store.__inbox = getInboxItems().map((item) =>
    item.id === id
      ? { ...item, status, line: line ?? item.line, reason: null, stage: item.stage === "needs_review" ? "extracted" : item.stage }
      : item,
  );
}

export function addUploadedMail(mail: ParsedMail): UploadOutcome {
  const result = acceptUpload(getInboxItems(), mail, { id: crypto.randomUUID(), now: new Date() });
  store.__inbox = result.items;
  return result.outcome;
}
