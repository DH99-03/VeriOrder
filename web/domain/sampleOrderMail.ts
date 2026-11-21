// 심사·시연용 "샘플 주문 메일로 체험": 등록된 가상 거래처(가상식당)가 보낸 주문 메일 한 통을 만든다.
// Message-ID는 전체에서 한 번만 접수되므로(FR-002) 누를 때마다 다른 id를 넣어 여러 사람이 여러 번 눌러도 새로 접수되게 한다.
// id와 시각은 밖에서 넣는다(같은 입력이면 같은 메일). 내용은 모두 가상 자료다.

export const SAMPLE_SENDER = "order@gasang-sikdang.example";

const DAY_MS = 24 * 60 * 60 * 1000;

export function sampleOrderMail(id: string, now: Date): string {
  const due = new Date(now.getTime() + 7 * DAY_MS).toISOString().slice(0, 10);
  const po = `PO-DEMO-${id.slice(0, 8).toUpperCase()}`;
  return [
    `From: 가상식당 <${SAMPLE_SENDER}>`,
    "To: orders@sample-supplier.example",
    "Subject: [샘플] 주문 드립니다",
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
    "대파 40단, 단가 2,800원입니다.",
    "",
  ].join("\r\n");
}
