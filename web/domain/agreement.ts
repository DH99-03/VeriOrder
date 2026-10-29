// 합의 사실 저장(S-03 안, 조각 23)의 순수 규칙. 담당자가 확인한 값만 저장하고, 저장한 값은 고치거나 지울 수 없다.
// 서버 규칙은 docs/features/api-flow.md 3-3이 기준이다: 단가·수량·납기는 값(숫자 또는 날짜)이 있어야 하고 음수는 안 되며(0은 허용),
// 한 줄 설명은 필수에 300자 이하이다. AI·챗봇은 이 길을 쓰지 않는다.
export const AGREEMENT_KINDS = {
  unit_price: "단가",
  quantity: "수량",
  delivery_date: "납기",
  other: "그 밖의 조건",
} as const;
export type AgreementKind = keyof typeof AGREEMENT_KINDS;
export const isAgreementKind = (v: unknown): v is AgreementKind => typeof v === "string" && v in AGREEMENT_KINDS;

export const MAX_SUMMARY = 300;
export const CURRENCIES = ["KRW", "USD"] as const;

export type AgreementInput = {
  kind: AgreementKind | "";
  productName: string; // "" = 품목과 관계없는 합의
  valueNumber: string;
  valueDate: string; // YYYY-MM-DD
  unit: string;
  currency: string;
  summary: string;
  effectiveFrom: string; // YYYY-MM-DD
  evidence: { source: string; location: string };
};

// 저장된 합의 한 줄(화면 모양). 값은 고치거나 지울 수 없고, 같은 거래처·품목·종류를 다시 저장하면 이전 줄은 "대체됨"이 된다.
export type SavedAgreement = {
  id: string;
  requestId: string;
  customerName: string;
  input: AgreementInput;
  state: "current" | "superseded";
  createdAt: string;
};

export type AgreementField = "kind" | "valueNumber" | "valueDate" | "unit" | "currency" | "summary" | "effectiveFrom";
export type AgreementErrors = Partial<Record<AgreementField, string>>;

const NUMBER = /^\d+(\.\d+)?$/;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

// 화면에서 천 단위 쉼표를 쓴 값(1,400)은 쉼표를 빼고 서버에 문자열로 보낸다.
export const normalizeNumber = (text: string) => text.trim().replace(/,/g, "");

export function isRealDate(text: string): boolean {
  if (!DATE.test(text)) return false;
  const d = new Date(`${text}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === text;
}

// 어느 칸이 왜 잘못인지를 칸별로 돌려준다(비어 있으면 저장할 수 있다). 서버가 다시 확인하므로 화면 쪽 검사는 안내용이다.
export function validateAgreement(input: AgreementInput): AgreementErrors {
  const errors: AgreementErrors = {};
  if (input.kind === "") errors.kind = "합의 종류를 골라 주세요.";
  const needsNumber = input.kind === "unit_price" || input.kind === "quantity";
  const needsDate = input.kind === "delivery_date";
  if (needsNumber) {
    const n = normalizeNumber(input.valueNumber);
    if (n === "") errors.valueNumber = "값을 입력해 주세요.";
    else if (n.startsWith("-")) errors.valueNumber = "음수는 저장할 수 없어요.";
    else if (!NUMBER.test(n)) errors.valueNumber = "숫자만 입력해 주세요. 예: 1400 또는 1,400";
    if (input.unit === "") errors.unit = "단위를 목록에서 골라 주세요(미리 선택하지 않아요).";
  }
  if (input.kind === "unit_price" && input.currency === "") errors.currency = "통화를 골라 주세요.";
  if (needsDate && !isRealDate(input.valueDate)) errors.valueDate = "납기 날짜를 입력해 주세요.";
  const summary = input.summary.trim();
  if (summary === "") errors.summary = "한 줄 설명을 입력해 주세요.";
  else if (summary.length > MAX_SUMMARY) errors.summary = `한 줄 설명은 ${MAX_SUMMARY}자 이하로 써 주세요(지금 ${summary.length}자).`;
  if (!isRealDate(input.effectiveFrom)) errors.effectiveFrom = "합의 적용일을 입력해 주세요.";
  return errors;
}

export type AgreementIds = { customerId: string; productId: string | null; sourceMailId: string; requestId: string | null };

// POST /api/agreement_save 요청 본문. 입력이 검증을 통과했다는 전제이고, 고르지 않은 값은 null로 보낸다.
export function agreementRequestBody(ids: AgreementIds, input: AgreementInput) {
  const isNumber = input.kind === "unit_price" || input.kind === "quantity";
  return {
    customer_id: ids.customerId,
    product_id: ids.productId,
    kind: input.kind,
    value_number: isNumber ? normalizeNumber(input.valueNumber) : null,
    value_date: input.kind === "delivery_date" ? input.valueDate : null,
    unit: input.unit || null,
    currency: input.currency || null,
    summary: input.summary.trim(),
    effective_from: input.effectiveFrom,
    source_mail_id: ids.sourceMailId,
    request_id: ids.requestId,
    evidence: input.evidence,
  };
}

// 서버가 돌려주는 상태별 화면 문구("무슨 일, 왜, 어떻게"). 422는 서버가 준 문장을 그대로 보인다.
export function agreementResultMessage(status: number, serverError?: string, replaced = false): { ok: boolean; text: string } {
  switch (status) {
    case 200:
      return { ok: true, text: replaced ? "합의를 저장했어요. 같은 거래처·품목·종류의 이전 값은 '대체됨'으로 남아요." : "합의를 저장했어요." };
    case 400:
      return { ok: false, text: "입력한 값 중 잘못된 칸이 있어요. 표시된 칸을 고친 뒤 다시 저장해 주세요." };
    case 401:
      return { ok: false, text: "로그인 정보가 없거나 만료됐어요. 다시 로그인한 뒤 저장해 주세요." };
    case 403:
      return { ok: false, text: "합의 저장은 영업지원팀 계정만 할 수 있어요." };
    case 404:
      return { ok: false, text: "이 메일을 찾을 수 없어요. 본인이 접수한 건에서 저장해 주세요." };
    case 422:
      return { ok: false, text: `${serverError || "저장할 수 없는 값이에요."} 거래처와 품목 기준 자료를 확인해 주세요.` };
    default:
      return { ok: false, text: "저장하지 못했어요. 잠시 뒤 다시 시도해 주세요." };
  }
}

// 근거 카드에서 눌러 둔 값의 이름("1번째 줄 단가 1,416")으로 합의 종류를 미리 제안한다. 제안일 뿐이고 담당자가 확인해서 바꿀 수 있다.
export function suggestKind(label: string): AgreementKind | "" {
  const field = label.match(/(단가|수량|단위|품명)/)?.[1];
  return field === "단가" ? "unit_price" : field === "수량" ? "quantity" : "";
}
