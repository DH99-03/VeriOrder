import assert from "node:assert/strict";
import { test } from "node:test";
import { composeOptions, SUBJECT_PREVIEW } from "./outboundCompose.ts";

const item = (id: string, over: Partial<{ subject: string; customerName: string | null; receivedAt: string }> = {}) => ({
  id, subject: "주문 드립니다", customerName: "가상식당", receivedAt: "2026-10-29T02:10:00+00:00", ...over,
});

test("접수 건 선택지는 거래처 · 제목 · 받은 시각 순서로 한 줄씩 보이고 id를 값으로 갖는다", () => {
  const [option] = composeOptions([item("r1")]);
  assert.equal(option.id, "r1");
  assert.match(option.label, /^가상식당 · 주문 드립니다 · /);
});

test("거래처를 못 찾은 접수 건은 거래처 미식별로 보이고 긴 제목은 줄인다", () => {
  const [option] = composeOptions([item("r1", { customerName: null, subject: "가".repeat(SUBJECT_PREVIEW + 10) })]);
  assert.match(option.label, /^거래처 미식별 · /);
  assert.ok(option.label.includes("가".repeat(SUBJECT_PREVIEW) + "…"));
  assert.ok(!option.label.includes("가".repeat(SUBJECT_PREVIEW + 1)));
});

test("제목이 비어 있으면 (제목 없음)으로 보이고 접수 건이 없으면 선택지도 없다", () => {
  assert.match(composeOptions([item("r1", { subject: "  " })])[0].label, /\(제목 없음\)/);
  assert.deepEqual(composeOptions([]), []);
});
