import { agreementRequestBody, agreementResultMessage, isAgreementKind, validateAgreement, type AgreementErrors, type AgreementInput } from "../domain/agreement.ts";
import { matchProduct, type CatalogProduct } from "../domain/registerBody.ts";
import { unitsOf } from "./mockCatalog.ts";

// 합의 저장(실제 DB). 서버 함수에 보내는 일(post)을 바깥에서 받아 서버 없이 시험할 수 있다.
// 거래처·메일·접수 건 id는 화면이 보낸 값이 아니라 서버가 읽은 접수 건에서 온다(SaveContext).
export type Post = (path: string, payload: unknown) => Promise<{ status: number; body: unknown }>;
export type SaveContext = { requestId: string; customerId: string | null; mailMessageId: string | null; catalog: readonly CatalogProduct[] };
export type SaveOutcome = { ok: boolean; text: string; errors?: AgreementErrors };

const fail = (text: string, errors?: AgreementErrors): SaveOutcome => ({ ok: false, text, errors });

// 화면의 단위 목록 칸용: 품목 이름과 별칭 → 그 품목의 단위 목록. 단위 목록이 없는 품목은 넣지 않는다(화면이 기본 목록을 쓴다).
export function unitsByName(catalog: readonly CatalogProduct[]): Record<string, string[]> {
  const out: Record<string, string[]> = {};
  for (const product of catalog) {
    if (!product.units?.length) continue;
    for (const name of [product.name, ...product.aliases]) out[name] = [...product.units];
  }
  return out;
}

export async function saveAgreementVia(post: Post, ctx: SaveContext, input: AgreementInput): Promise<SaveOutcome> {
  if (ctx.customerId === null) return fail("거래처가 정해진 접수 건에서만 합의를 저장할 수 있어요. 거래처를 먼저 확인해 주세요.");
  if (ctx.mailMessageId === null) return fail(agreementResultMessage(404).text);
  if (!input || typeof input !== "object" || !isAgreementKind(input.kind)) return fail(agreementResultMessage(400).text, { kind: "합의 종류를 골라 주세요." });

  const errors = validateAgreement(input);
  const product = input.productName === "" ? null : matchProduct(input.productName, ctx.catalog);
  if (input.productName !== "" && !product) return fail(agreementResultMessage(422, "상품 목록에 없는 품목이에요.").text);
  // 단위는 그 품목의 단위 목록에서만 고른다(자유 입력 없음). 목록이 없는 품목은 기본 목록을 쓴다.
  const units = product?.units?.length ? product.units : unitsOf(input.productName);
  if (input.unit !== "" && !units.includes(input.unit)) errors.unit = "목록에 없는 단위예요. 목록에서 골라 주세요.";
  if (Object.keys(errors).length > 0) return fail(agreementResultMessage(400).text, errors);

  const body = agreementRequestBody(
    { customerId: ctx.customerId, productId: product?.id ?? null, sourceMailId: ctx.mailMessageId, requestId: ctx.requestId },
    input,
  );
  const { status, body: reply } = await post("/api/agreement_save", body);
  const serverError = (reply as { error?: unknown } | null)?.error;
  const message = agreementResultMessage(status, typeof serverError === "string" ? serverError : undefined);
  return { ok: message.ok, text: message.text };
}
