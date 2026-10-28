import { acceptUpload, type InboxItem, type ParsedMail, type UploadOutcome } from "../domain/inbox";

const HOUR = 3_600_000;

// 가상(시험 자료). 거래처 이름은 fixtures/catalog와 같다. 상태 조합이 골고루 보이게 만들었다.
function seed(now: number): InboxItem[] {
  const at = (hoursAgo: number) => new Date(now - hoursAgo * HOUR).toISOString();
  const make = (n: number, part: Omit<InboxItem, "id" | "messageId" | "source">): InboxItem => ({
    id: `sample-${n}`,
    messageId: `sample-${n}@sample.example`,
    source: n % 2 === 0 ? "gmail" : "upload",
    ...part,
  });
  return [
    make(1, { subject: "5월 3주차 주문 드립니다", sender: "가상식당 구매팀", customerName: "가상식당", format: "본문", status: "requested", stage: "extracted", receivedAt: at(1) }),
    make(2, { subject: "급한 주문입니다", sender: "가상식당 구매팀", customerName: "가상식당", format: "본문", status: "requested", stage: "needs_review", receivedAt: at(2) }),
    make(3, { subject: "급식 주문서 첨부드립니다", sender: "가상급식센터", customerName: "가상급식센터", format: "엑셀 첨부", status: "requested", stage: "awaiting_reply", receivedAt: at(5) }),
    make(4, { subject: "Order list (USD)", sender: "Gasang Import", customerName: "가상수입식품", format: "PDF 첨부", status: "approved", stage: "extracted", receivedAt: at(26) }),
    make(5, { subject: "문의드립니다", sender: "unknown@sample.example", customerName: null, format: "본문", status: "rejected", stage: "classified", receivedAt: at(50) }),
    make(6, { subject: "5월 2주차 주문", sender: "가상식당 구매팀", customerName: "가상식당", format: "본문", status: "done", stage: "extracted", receivedAt: at(74) }),
    make(7, { subject: "Re: 5월 3주차 주문 드립니다", sender: "가상식당 구매팀", customerName: "가상식당", format: "본문", status: "requested", stage: "extracted", receivedAt: at(0.5) }),
  ];
}

// shortcut: 서버를 켠 동안만 기억하는 메모리 저장소이고 사용자 구분이 없다(역할 하나가 한 접수함). DB 연결 때 사용자별 조회로 바꾼다.
const store = globalThis as unknown as { __inbox?: InboxItem[] };

export function getInboxItems(): InboxItem[] {
  store.__inbox ??= seed(Date.now());
  return store.__inbox;
}

export function setInboxStatus(id: string, status: InboxItem["status"]) {
  store.__inbox = getInboxItems().map((item) => (item.id === id ? { ...item, status } : item));
}

export function addUploadedMail(mail: ParsedMail): UploadOutcome {
  const result = acceptUpload(getInboxItems(), mail, { id: crypto.randomUUID(), now: new Date() });
  store.__inbox = result.items;
  return result.outcome;
}
