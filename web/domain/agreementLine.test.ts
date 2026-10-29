import assert from "node:assert/strict";
import { test } from "node:test";
import type { AgreementInput, SavedAgreement } from "./agreement.ts";
import { evidenceText, replacedBy, valueText } from "./agreementLine.ts";

const input = (over: Partial<AgreementInput> = {}): AgreementInput => ({
  kind: "unit_price", productName: "양파", valueNumber: "1200", valueDate: "", unit: "kg", currency: "KRW",
  summary: "설명", effectiveFrom: "2026-10-29", evidence: { source: "body", location: "4번째 문장" }, ...over,
});
const saved = (id: string, createdAt: string, over: Partial<AgreementInput> = {}, customerName = "가상식당"): SavedAgreement =>
  ({ id, requestId: "r1", customerName, input: input(over), state: "current", createdAt });

test("단가·수량·납기는 값을 사람이 읽는 말로 보인다", () => {
  assert.equal(valueText(input()), "1,200원/kg");
  assert.equal(valueText(input({ currency: "USD", valueNumber: "12.5" })), "12.5 USD/kg");
  assert.equal(valueText(input({ kind: "quantity", valueNumber: "1500", currency: "" })), "1,500 kg");
  assert.equal(valueText(input({ kind: "delivery_date", valueDate: "2026-11-05", valueNumber: "" })), "2026-11-05");
});

test("값이 없거나 0이거나 단위가 없는 경우도 어색하지 않게 보인다", () => {
  assert.equal(valueText(input({ kind: "other", valueNumber: "" })), "");
  assert.equal(valueText(input({ valueNumber: "0" })), "0원/kg");
  assert.equal(valueText(input({ unit: "" })), "1,200원");
  assert.equal(valueText(input({ valueNumber: "" })), "");
});

test("근거는 출처와 위치를 함께 보이고 비어 있으면 빈 글이다", () => {
  assert.equal(evidenceText({ source: "body", location: "4번째 문장" }), "메일 본문 · 4번째 문장");
  assert.equal(evidenceText({ source: "attachment", location: "표 2행" }), "attachment · 표 2행");
  assert.equal(evidenceText({ source: "", location: "" }), "");
});

test("같은 거래처·품목·종류를 나중에 저장한 줄이 앞 줄을 대체한 줄이다", () => {
  const first = saved("a1", "2026-10-29T01:28:00Z");
  const second = saved("a2", "2026-10-29T02:03:00Z", { valueNumber: "1300" });
  const third = saved("a3", "2026-10-29T03:00:00Z", { valueNumber: "1400" });
  const other = saved("a4", "2026-10-29T02:30:00Z", { productName: "대파" });
  const all = [first, second, third, other];
  assert.equal(replacedBy(all, first)?.id, "a2");
  assert.equal(replacedBy(all, second)?.id, "a3");
  assert.equal(replacedBy(all, third), null);
  assert.equal(replacedBy(all, other), null);
});

test("거래처나 종류가 다르면 대체한 줄로 보지 않는다", () => {
  const first = saved("a1", "2026-10-29T01:00:00Z");
  assert.equal(replacedBy([first, saved("a2", "2026-10-29T02:00:00Z", {}, "다른식당")], first), null);
  assert.equal(replacedBy([first, saved("a3", "2026-10-29T02:00:00Z", { kind: "quantity" })], first), null);
});
