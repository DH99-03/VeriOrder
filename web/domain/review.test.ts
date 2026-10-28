import assert from "node:assert/strict";
import { test } from "node:test";
import { approvalBlockers, diffLines, editsFromForm, issuesOf, type Field, type ReviewDetail, type ReviewLine } from "./review.ts";

const field = (value: string | null, ambiguous = false): Field => ({
  value,
  evidence: value === null ? null : { kind: "body", location: "1번째 문장" },
  ambiguous,
});
const line = (name: string | null, qty: string | null, unit: string | null, price: string | null = null): ReviewLine => ({
  productName: field(name),
  quantity: field(qty),
  unit: field(unit),
  unitPrice: field(price),
  check: { level: "unknown", message: "" },
});
const detail = (lines: ReviewLine[], customerName: string | null = "가상식당"): ReviewDetail => ({
  itemId: "x",
  customerName,
  header: { poNumber: field(null), shipTo: field(null), desiredDate: field(null) },
  chunks: [],
  lines,
  verdict: { kind: "new" },
  unknowns: [],
});

test("단위가 비면 확인할 곳에 모이고 승인할 수 없다", () => {
  const d = detail([line("양파", "10", null)]);
  assert.deepEqual(issuesOf(d), [{ label: "양파 · 단위", reason: "원문에 없음" }]);
  assert.deepEqual(approvalBlockers(d), ["1번째 줄 단위 입력 필요"]);
});

test("담당자가 빈 칸을 채우면 승인할 수 있다", () => {
  const d = detail([line("양파", "10", null)]);
  assert.deepEqual(approvalBlockers(d, { "0.unit": "kg" }), []);
});

test("공백만 입력한 값은 채운 것으로 보지 않는다", () => {
  const d = detail([line("양파", "10", null)]);
  assert.equal(approvalBlockers(d, { "0.unit": "   " }).length, 1);
});

test("거래처를 식별하지 못하면 승인할 수 없다", () => {
  assert.deepEqual(approvalBlockers(detail([line("양파", "10", "kg")], null)), ["거래처를 선택해야 해요"]);
  assert.deepEqual(approvalBlockers(detail([line("양파", "10", "kg")], null), {}, "가상식당"), []);
});

test("근거가 불확실한 값은 확인할 곳에 올라온다", () => {
  const l = line("양파", "10", "kg");
  l.quantity = field("10", true);
  assert.deepEqual(issuesOf(detail([l])), [{ label: "양파 · 수량", reason: "근거가 불확실" }]);
});

test("변경 전후는 새로 읽은 값이 달라진 칸만 보인다", () => {
  const before = [{ productName: "양파", quantity: "2", unit: "박스", unitPrice: "1,200" }];
  const after = [line("양파", "3", "박스", null)];
  assert.deepEqual(diffLines(before, after), [{ productName: "양파", field: "quantity", before: "2", after: "3" }]);
});

test("폼 값을 줄별 입력값으로 바꾼다", () => {
  const form = new Map([["l0_unit", "kg"]]);
  assert.deepEqual(editsFromForm((n) => form.get(n) ?? null, 1), { "0.unit": "kg" });
});
