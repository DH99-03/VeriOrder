import type { AgreementInput, SavedAgreement } from "./agreement.ts";

// 저장한 합의 목록의 한 줄을 사람이 읽는 말로 만든다. 설명 문장(summary)은 담당자가 적은 것이라 값은 따로 보여 준다.
const withCommas = (n: string) => n.replace(/^(-?\d+)/, (int) => int.replace(/\B(?=(\d{3})+(?!\d))/g, ","));

export function valueText(input: AgreementInput): string {
  if (input.kind === "delivery_date") return input.valueDate;
  if (input.valueNumber === "") return "";
  const number = withCommas(input.valueNumber);
  if (input.kind === "unit_price") {
    const price = input.currency === "KRW" ? `${number}원` : `${number} ${input.currency}`.trim();
    return input.unit ? `${price}/${input.unit}` : price;
  }
  return input.unit ? `${number} ${input.unit}` : number;
}

export const evidenceText = ({ source, location }: AgreementInput["evidence"]): string =>
  [source === "body" ? "메일 본문" : source, location].filter(Boolean).join(" · ");

// 같은 거래처·품목·종류를 나중에 저장한 줄 중 가장 이른 것. 없으면 null(아직 현재 값).
export function replacedBy(all: readonly SavedAgreement[], target: SavedAgreement): SavedAgreement | null {
  const at = Date.parse(target.createdAt);
  const later = all.filter((a) => a.customerName === target.customerName && a.input.productName === target.input.productName
    && a.input.kind === target.input.kind && Date.parse(a.createdAt) > at);
  return later.sort((a, b) => Date.parse(a.createdAt) - Date.parse(b.createdAt))[0] ?? null;
}
