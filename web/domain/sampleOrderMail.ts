// 심사·시연용 "샘플 주문 메일로 체험": 등록된 가상 거래처(가상식당)가 보낸 주문 메일 한 통을 만든다.
// Message-ID는 전체에서 한 번만 접수되므로(FR-002) 누를 때마다 다른 id를 넣어 여러 사람이 여러 번 눌러도 새로 접수되게 한다.
// id와 시각은 밖에서 넣는다(같은 입력이면 같은 메일). 내용은 모두 가상 자료다.

export const SAMPLE_SENDER = "order@gasang-sikdang.example";
export const SAMPLE_SUBJECT = "[샘플] 주문 드립니다";

// 한 번 누를 때마다 AI 추출 1회(무료 등급 하루 한도)와 접수 건 1줄이 생기므로 한 계정이 짧은 시간에 연달아 만들지 못하게 한다.
export const SAMPLE_LIMIT = { max: 3, windowMinutes: 10 } as const;

const DAY_MS = 24 * 60 * 60 * 1000;

// 품목은 kg 단위 양파 하나만 둔다: "단" 같은 단위를 넣으면 승인한 뒤 그 계정의 분석 카드(kg당 환산)가 바뀔 수 있다.
// 단가 1,200원은 시연 계정에 이미 승인된 양파 주문과 같은 값이라 카드 숫자도 달라지지 않는다.
export function sampleOrderMail(id: string, now: Date): string {
  const due = new Date(now.getTime() + 7 * DAY_MS).toISOString().slice(0, 10);
  const po = `PO-DEMO-${id.slice(0, 8).toUpperCase()}`;
  return [
    `From: 가상식당 <${SAMPLE_SENDER}>`,
    "To: orders@sample-supplier.example",
    `Subject: ${SAMPLE_SUBJECT}`,
    `Date: ${now.toUTCString()}`,
    `Message-ID: <sample-${id}@gasang-sikdang.example>`,
    "MIME-Version: 1.0",
    "Content-Type: text/plain; charset=UTF-8",
    "Content-Transfer-Encoding: 8bit",
    "",
    "안녕하세요, 가상식당입니다.",
    `발주번호는 ${po}입니다.`,
    `납품지는 가상시 가상구 샘플로 1이고 납기는 ${due}입니다.`,
    "양파 100kg, 단가 1,200원입니다.",
    "",
  ].join("\r\n");
}

// recent: 이 계정이 만든 샘플의 접수 시각들. 창(10분) 안의 개수가 상한에 닿았으면 true.
export function sampleLimitReached(recent: readonly Date[], now: Date): boolean {
  const since = now.getTime() - SAMPLE_LIMIT.windowMinutes * 60_000;
  return recent.filter((at) => at.getTime() > since).length >= SAMPLE_LIMIT.max;
}
