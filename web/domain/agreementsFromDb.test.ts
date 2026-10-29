import assert from "node:assert/strict";
import { test } from "node:test";
import { toSavedAgreement, toSavedAgreements, type DbAgreementRow } from "./agreementsFromDb.ts";

const row = (over: Partial<DbAgreementRow> = {}): DbAgreementRow => ({
  id: "a1",
  kind: "unit_price",
  value_number: "1400",
  value_date: null,
  unit: "kg",
  currency: "KRW",
  summary: "양파 단가 1,400원으로 합의",
  effective_from: "2026-11-01",
  state: "current",
  request_id: "r1",
  evidence: { source: "body", location: "2번째 줄" },
  created_at: "2026-10-29T01:00:00Z",
  customers: { name: "가상식당" },
  products: { name: "양파" },
  ...over,
});

test("DB 행이 저장된 합의 한 줄로 바뀐다", () => {
  const saved = toSavedAgreement(row())!;
  assert.equal(saved.customerName, "가상식당");
  assert.equal(saved.requestId, "r1");
  assert.equal(saved.state, "current");
  assert.deepEqual(saved.input, {
    kind: "unit_price", productName: "양파", valueNumber: "1400", valueDate: "", unit: "kg", currency: "KRW",
    summary: "양파 단가 1,400원으로 합의", effectiveFrom: "2026-11-01", evidence: { source: "body", location: "2번째 줄" },
  });
});

test("대체된 줄은 대체됨으로 남고, 숫자 값(0 포함)은 문자열로 보인다", () => {
  assert.equal(toSavedAgreement(row({ state: "superseded" }))!.state, "superseded");
  assert.equal(toSavedAgreement(row({ value_number: 0 }))!.input.valueNumber, "0");
  assert.equal(toSavedAgreement(row({ value_number: null, kind: "other" }))!.input.valueNumber, "");
});

test("품목·적용일·근거가 없는 합의도 빈 값으로 읽는다", () => {
  const saved = toSavedAgreement(row({ products: null, effective_from: null, evidence: null, customers: null }))!;
  assert.equal(saved.input.productName, "");
  assert.equal(saved.input.effectiveFrom, "");
  assert.deepEqual(saved.input.evidence, { source: "", location: "" });
  assert.equal(saved.customerName, "");
});

test("알 수 없는 종류의 행은 건너뛴다", () => {
  assert.equal(toSavedAgreement(row({ kind: "discount" })), null);
  assert.deepEqual(toSavedAgreements([row({ id: "a1" }), row({ id: "a2", kind: "x" })]).map((a) => a.id), ["a1"]);
});
