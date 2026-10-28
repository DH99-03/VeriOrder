import assert from "node:assert/strict";
import { test } from "node:test";
import { agreementRequestBody, agreementResultMessage, isRealDate, MAX_SUMMARY, normalizeNumber, suggestKind, validateAgreement, type AgreementInput } from "./agreement.ts";

const base: AgreementInput = {
  kind: "unit_price",
  productName: "양파",
  valueNumber: "1,400",
  valueDate: "",
  unit: "kg",
  currency: "KRW",
  summary: "양파 단가 1,400원으로 인상",
  effectiveFrom: "2026-11-01",
  evidence: { source: "body", location: "본문 · 1번째 문장" },
};

test("올바른 입력은 오류가 없다", () => {
  assert.deepEqual(validateAgreement(base), {});
  assert.deepEqual(validateAgreement({ ...base, kind: "other", valueNumber: "", unit: "", currency: "", summary: "배송은 새벽 6시 이전" }), {});
});

test("단가·수량은 값과 단위가 필요하고 음수는 안 되며 0은 허용한다", () => {
  assert.ok(validateAgreement({ ...base, valueNumber: "" }).valueNumber);
  assert.match(validateAgreement({ ...base, valueNumber: "-5" }).valueNumber ?? "", /음수/);
  assert.ok(validateAgreement({ ...base, valueNumber: "열 개" }).valueNumber);
  assert.deepEqual(validateAgreement({ ...base, valueNumber: "0" }), {});
  assert.match(validateAgreement({ ...base, unit: "" }).unit ?? "", /미리 선택하지 않아요/);
  assert.ok(validateAgreement({ ...base, currency: "" }).currency);
  assert.equal(validateAgreement({ ...base, kind: "quantity", currency: "" }).currency, undefined);
});

test("납기는 실제 날짜가 필요하고 종류·설명·적용일은 필수다", () => {
  assert.ok(validateAgreement({ ...base, kind: "delivery_date", unit: "", currency: "", valueDate: "" }).valueDate);
  assert.ok(validateAgreement({ ...base, kind: "delivery_date", unit: "", currency: "", valueDate: "2026-02-30" }).valueDate);
  assert.deepEqual(validateAgreement({ ...base, kind: "delivery_date", unit: "", currency: "", valueDate: "2026-11-05" }), {});
  assert.ok(validateAgreement({ ...base, kind: "" }).kind);
  assert.ok(validateAgreement({ ...base, summary: "   " }).summary);
  assert.ok(validateAgreement({ ...base, summary: "가".repeat(MAX_SUMMARY + 1) }).summary);
  assert.deepEqual(validateAgreement({ ...base, summary: "가".repeat(MAX_SUMMARY) }), {});
  assert.ok(validateAgreement({ ...base, effectiveFrom: "" }).effectiveFrom);
});

test("날짜와 숫자 정리", () => {
  assert.equal(isRealDate("2026-10-28"), true);
  assert.equal(isRealDate("2026-13-01"), false);
  assert.equal(isRealDate("26-10-28"), false);
  assert.equal(normalizeNumber(" 1,400 "), "1400");
});

test("요청 본문은 종류에 맞는 값만 싣고 나머지는 null이다", () => {
  const ids = { customerId: "c-1", productId: "p-1", sourceMailId: "m-1", requestId: "r-1" };
  const price = agreementRequestBody(ids, base);
  assert.equal(price.value_number, "1400");
  assert.equal(price.value_date, null);
  assert.equal(price.unit, "kg");
  assert.equal(price.request_id, "r-1");
  const delivery = agreementRequestBody({ ...ids, productId: null }, { ...base, kind: "delivery_date", valueDate: "2026-11-05", unit: "", currency: "", valueNumber: "999" });
  assert.equal(delivery.value_number, null);
  assert.equal(delivery.value_date, "2026-11-05");
  assert.equal(delivery.unit, null);
  assert.equal(delivery.product_id, null);
});

test("상태별 문구: 저장됨(대체됨 안내), 로그인·권한·메일 없음, 서버 문장 그대로", () => {
  assert.equal(agreementResultMessage(200).ok, true);
  assert.match(agreementResultMessage(200, undefined, true).text, /대체됨/);
  assert.match(agreementResultMessage(401).text, /다시 로그인/);
  assert.match(agreementResultMessage(403).text, /영업지원팀/);
  assert.match(agreementResultMessage(404).text, /본인이 접수한 건/);
  assert.match(agreementResultMessage(422, "상품을 찾을 수 없습니다.").text, /상품을 찾을 수 없습니다\./);
  assert.equal(agreementResultMessage(500).ok, false);
});

test("누른 값 이름으로 합의 종류를 제안한다", () => {
  assert.equal(suggestKind("단가 1,400"), "unit_price");
  assert.equal(suggestKind("1번째 줄 단가 1,416"), "unit_price");
  assert.equal(suggestKind("2번째 줄 수량 10"), "quantity");
  assert.equal(suggestKind("1번째 줄 단위 (비어 있음)"), "");
  assert.equal(suggestKind("메일 본문"), "");
});
