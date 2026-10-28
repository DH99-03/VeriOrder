import assert from "node:assert/strict";
import { test } from "node:test";
import type { AgreementInput } from "../domain/agreement.ts";
import { getAgreements, saveAgreement } from "./mockAgreements.ts";

const input = (value: string, over: Partial<AgreementInput> = {}): AgreementInput => ({
  kind: "unit_price",
  productName: "양파",
  valueNumber: value,
  valueDate: "",
  unit: "kg",
  currency: "KRW",
  summary: `양파 단가 ${value}원`,
  effectiveFrom: "2026-11-01",
  evidence: { source: "body", location: "본문 · 1번째 문장" },
  ...over,
});

test("같은 거래처·품목·종류를 다시 저장하면 이전 줄은 지워지지 않고 대체됨으로 남는다", () => {
  const first = saveAgreement("test-req-1", "가상식당", input("1400"));
  assert.equal(first.replaced, false);
  const second = saveAgreement("test-req-1", "가상식당", input("1500"));
  assert.equal(second.replaced, true);
  const rows = getAgreements("test-req-1");
  assert.deepEqual(rows.map((r) => [r.input.valueNumber, r.state]), [["1400", "superseded"], ["1500", "current"]]);
});

test("다른 품목·종류·거래처의 합의는 서로 대체하지 않는다", () => {
  saveAgreement("test-req-2", "가상식당", input("1400"));
  saveAgreement("test-req-2", "가상식당", input("1400", { productName: "대파" }));
  saveAgreement("test-req-2", "가상식당", input("10", { kind: "quantity" }));
  const other = saveAgreement("test-req-2", "가상급식센터", input("1400"));
  assert.equal(other.replaced, false);
  assert.equal(getAgreements("test-req-2").filter((r) => r.state === "current").length, 4);
});
