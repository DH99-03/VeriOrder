import type { ReviewLine } from "./review.ts";

// 확인 화면에서 확정한 값 → POST /api/request_register 본문(docs/features/api-flow.md 3-2).
// 환산 수량과 원화 단가는 서버가 계산하므로 보내지 않는다. 숫자는 문자열, 날짜는 YYYY-MM-DD로 보낸다.
export type CatalogProduct = { id: string; name: string; aliases: string[]; units?: string[] };
export type RegisterInput = {
  requestId: string;
  customerId: string;
  currency: string | null;
  header: { poNumber: string | null; shipTo: string | null; desiredDate: string | null };
  lines: readonly ReviewLine[];
};
export type RegisterBody = {
  request_id: string;
  customer_id: string;
  header: { po_number: string | null; ship_to: string | null; desired_date: string | null; currency: string | null };
  lines: { product_id: string; quantity: string; unit: string | null; unit_price: string | null; price_currency: string | null }[];
};

// 서버의 normalize_key와 같다: 공백을 하나로 줄이고 대소문자를 없앤다. 그 밖의 변형(부분 일치 등)은 하지 않는다.
const keyOf = (text: string) => text.split(/\s+/).filter(Boolean).join(" ").toLowerCase();

export function matchProduct(name: string, catalog: readonly CatalogProduct[]): CatalogProduct | null {
  const wanted = keyOf(name);
  return catalog.find((p) => [p.name, ...p.aliases].some((n) => keyOf(n) === wanted)) ?? null;
}

// 천 단위 쉼표와 공백, 숫자 앞뒤의 통화 표시("1,200원", "$12.5")는 지우고, 숫자 모양이 아니면 null.
// 추출값은 메일에 적힌 글자 그대로라 "원"이 붙어 오는 것이 보통이다(지우지 않으면 등록 전에 막힌다).
const CURRENCY_MARK = /^[₩$]|(?:원|달러|KRW|USD)$/gi;
export function numberText(value: string | null): string | null {
  const text = (value ?? "").replace(/[,\s]/g, "").replace(CURRENCY_MARK, "");
  return /^\d+(\.\d+)?$/.test(text) ? text : null;
}

// 납기는 정확한 날짜 모양일 때만 보낸다(2026-05-14, 2026.5.14, 2026년 5월 14일). "5월 14일"처럼 연도가 없으면 보내지 않는다.
export function isoDate(value: string | null): string | null {
  const m = (value ?? "").match(/^\s*(\d{4})\s*[-./년]\s*(\d{1,2})\s*[-./월]\s*(\d{1,2})\s*일?\s*$/);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const date = new Date(Date.UTC(y, mo - 1, d));
  if (date.getUTCFullYear() !== y || date.getUTCMonth() !== mo - 1 || date.getUTCDate() !== d) return null;
  return `${m[1]}-${String(mo).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

export function buildRegisterBody(input: RegisterInput, catalog: readonly CatalogProduct[]): { ok: true; body: RegisterBody } | { ok: false; message: string } {
  const lines: RegisterBody["lines"] = [];
  for (const [i, line] of input.lines.entries()) {
    const where = `${i + 1}번째 줄`;
    const name = line.productName.value ?? "";
    const product = matchProduct(name, catalog);
    if (!product) return { ok: false, message: `${where}의 품목 "${name}"을(를) 상품 목록에서 찾지 못했어요. 회사 설정의 상품 이름·별칭을 확인해 주세요.` };
    const quantity = numberText(line.quantity.value);
    if (quantity === null) return { ok: false, message: `${where}의 수량 "${line.quantity.value ?? ""}"을(를) 숫자로 읽을 수 없어요. 숫자만 입력해 주세요.` };
    const rawPrice = line.unitPrice.value;
    const hasPrice = rawPrice !== null && rawPrice.trim() !== "";
    const price = hasPrice ? numberText(rawPrice) : null;
    if (hasPrice && price === null) return { ok: false, message: `${where}의 단가 "${rawPrice}"을(를) 숫자로 읽을 수 없어요. 숫자만 입력하거나 비워 주세요.` };
    lines.push({ product_id: product.id, quantity, unit: line.unit.value, unit_price: price, price_currency: price === null ? null : input.currency });
  }
  if (lines.length === 0) return { ok: false, message: "읽은 주문 줄이 없어 등록할 수 없어요." };
  return {
    ok: true,
    body: {
      request_id: input.requestId,
      customer_id: input.customerId,
      header: { po_number: input.header.poNumber, ship_to: input.header.shipTo, desired_date: isoDate(input.header.desiredDate), currency: input.currency },
      lines,
    },
  };
}

// 서버의 응답 코드를 확인 화면 안내 코드로. 문구는 화면이 정해 둔 것만 보인다.
export type DecideResult = "approved" | "rejected" | "closed" | "gone" | "login" | "forbidden" | "invalid" | "failed";
export function decideResultFor(status: number, done: "approved" | "rejected"): DecideResult {
  if (status === 200) return done;
  if (status === 409) return "closed"; // 이미 처리됐거나 다른 곳에서 먼저 바뀜
  if (status === 404) return "gone"; // 없거나 내 접수 건이 아님(있는지도 알리지 않는다)
  if (status === 401) return "login";
  if (status === 403) return "forbidden";
  if (status === 400 || status === 422) return "invalid";
  return "failed";
}

// 납기에 연도가 없어 등록 본문에서 빠질 때 담당자에게 미리 알리는 한 줄. 문제가 없으면 null.
export function desiredDateNote(value: string | null): string | null {
  if (value === null || value.trim() === "" || isoDate(value) !== null) return null;
  return `납기 "${value}"에 연도가 없어 납기를 비워서 등록해요. 필요하면 연도까지 포함해 직접 입력해 주세요.`;
}
