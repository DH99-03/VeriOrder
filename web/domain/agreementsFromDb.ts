import { isAgreementKind, type SavedAgreement } from "./agreement.ts";

// DB 행(agreements + 거래처·상품 이름) → 저장된 합의 한 줄(SavedAgreement). 화면은 SavedAgreement만 알고 DB 모양을 모른다.
export type DbAgreementRow = {
  id: string;
  kind: string;
  value_number: string | number | null;
  value_date: string | null;
  unit: string | null;
  currency: string | null;
  summary: string;
  effective_from: string | null;
  state: string;
  request_id: string | null;
  evidence: unknown;
  created_at: string;
  customers: { name: string } | null;
  products: { name: string } | null;
};

const text = (v: unknown) => (typeof v === "string" ? v : "");

// 알 수 없는 종류의 행은 화면에 잘못 보이지 않도록 건너뛴다(null).
export function toSavedAgreement(row: DbAgreementRow): SavedAgreement | null {
  if (!isAgreementKind(row.kind)) return null;
  const evidence = (row.evidence ?? {}) as Record<string, unknown>;
  return {
    id: row.id,
    requestId: row.request_id ?? "",
    customerName: row.customers?.name ?? "",
    input: {
      kind: row.kind,
      productName: row.products?.name ?? "",
      valueNumber: row.value_number === null ? "" : String(row.value_number),
      valueDate: row.value_date ?? "",
      unit: row.unit ?? "",
      currency: row.currency ?? "",
      summary: row.summary,
      effectiveFrom: row.effective_from ?? "",
      evidence: { source: text(evidence.source), location: text(evidence.location) },
    },
    state: row.state === "superseded" ? "superseded" : "current",
    createdAt: row.created_at,
  };
}

export const toSavedAgreements = (rows: readonly DbAgreementRow[]): SavedAgreement[] =>
  rows.map(toSavedAgreement).filter((a): a is SavedAgreement => a !== null);
