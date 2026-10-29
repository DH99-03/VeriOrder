"use server";

import { agreementResultMessage, isAgreementKind, validateAgreement, type AgreementErrors, type AgreementInput } from "../../domain/agreement";
import { saveAgreement } from "../../data/mockAgreements";
import { unitsOf } from "../../data/mockCatalog";
import { getReview } from "../../data/mockReview";
import { inboxMode } from "../../data/inboxSource";
import { saveAgreementVia } from "../../data/agreementSource";
import { loadCatalog, loadReview } from "../../data/reviewSource";
import { postJson } from "../../infra/serverApi";
import { requireAccess } from "../auth/guard";

export type AgreementResult = { ok: boolean; text: string; errors?: AgreementErrors; replaced?: boolean };

const fail = (text: string, errors?: AgreementErrors): AgreementResult => ({ ok: false, text, errors });

// 합의 사실 저장. 화면 검사만 믿지 않고 서버가 규칙을 다시 확인한다(담당자가 확인한 값만 저장, AI·챗봇은 이 길을 쓰지 않는다).
// shortcut: 지금은 시험 자료 저장소(메모리)에 저장한다. 거래처·품목 id를 Supabase에서 읽는 어댑터가 생기면
// 같은 입력을 agreementRequestBody()로 바꿔 POST /api/agreement_save를 Bearer sb-access-token으로 부르도록 바꾼다.
export async function saveAgreementAction(requestId: string, input: AgreementInput): Promise<AgreementResult> {
  await requireAccess("/inbox");
  if ((await inboxMode()) === "db") return saveFromDb(requestId, input);
  const detail = getReview(requestId);
  if (!detail) return fail(agreementResultMessage(404).text);
  if (detail.customerName === null) return fail("거래처가 정해진 접수 건에서만 합의를 저장할 수 있어요. 거래처를 먼저 확인해 주세요.");
  if (!input || typeof input !== "object" || !isAgreementKind(input.kind)) return fail(agreementResultMessage(400).text, { kind: "합의 종류를 골라 주세요." });

  const errors = validateAgreement(input);
  const lineProducts = detail.lines.map((l) => l.productName.value).filter((v): v is string => !!v);
  if (input.productName !== "" && !lineProducts.includes(input.productName)) return fail(agreementResultMessage(422, "이 접수 건에 없는 품목이에요.").text);
  // 단위는 품목의 단위 목록에서만 고른다(자유 입력 없음).
  if (input.unit !== "" && !unitsOf(input.productName).includes(input.unit)) errors.unit = "목록에 없는 단위예요. 목록에서 골라 주세요.";
  if (Object.keys(errors).length > 0) return fail(agreementResultMessage(400).text, errors);

  const { replaced } = saveAgreement(requestId, detail.customerName, input);
  return { ok: true, text: agreementResultMessage(200, undefined, replaced).text, replaced };
}

// 실제 DB: 거래처·메일·접수 건 id는 화면이 보낸 값이 아니라 서버가 읽은 접수 건에서 온다(남의 접수 건이면 읽히지 않아 404). 저장은 서버 함수가 한 번 더 확인한다.
async function saveFromDb(requestId: string, input: AgreementInput): Promise<AgreementResult> {
  const loaded = await loadReview(requestId);
  if (!loaded) return fail(agreementResultMessage(404).text);
  const catalog = await loadCatalog();
  if (!catalog) return fail("상품 목록을 읽지 못했어요. 잠시 뒤 다시 눌러 주세요.");
  return saveAgreementVia(postJson, { requestId, customerId: loaded.customerId, mailMessageId: loaded.mailMessageId, catalog }, input);
}
