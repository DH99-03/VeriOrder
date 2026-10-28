import type { AgreementInput } from "../domain/agreement";

// 가상(시험 자료). 합의 저장소다. 서버를 다시 켜면 처음(비어 있음)으로 돌아간다.
// 같은 거래처·품목·종류를 다시 저장하면 이전 줄은 지우지 않고 "대체됨"으로 남기고 유효한 줄은 하나뿐이다(PRD D16).
// 저장한 값은 고치거나 지우는 길이 없다. 접수함이 개별이라 본인이 저장한 것만 보인다(IA 10장, Q-17은 팀 결정 대기).
export type SavedAgreement = {
  id: string;
  requestId: string;
  customerName: string;
  input: AgreementInput;
  state: "current" | "superseded";
  createdAt: string;
};

type Store = { __agreements?: SavedAgreement[] };
const store = globalThis as unknown as Store;
const all = () => (store.__agreements ??= []);

export const getAgreements = (requestId: string): SavedAgreement[] => all().filter((a) => a.requestId === requestId);

export function saveAgreement(requestId: string, customerName: string, input: AgreementInput): { saved: SavedAgreement; replaced: boolean } {
  const same = (a: SavedAgreement) =>
    a.state === "current" && a.customerName === customerName && a.input.productName === input.productName && a.input.kind === input.kind;
  const replaced = all().some(same);
  store.__agreements = all().map((a) => (same(a) ? { ...a, state: "superseded" as const } : a));
  const saved: SavedAgreement = { id: `agr-${crypto.randomUUID().slice(0, 8)}`, requestId, customerName, input, state: "current", createdAt: new Date().toISOString() };
  store.__agreements.push(saved);
  return { saved, replaced };
}
