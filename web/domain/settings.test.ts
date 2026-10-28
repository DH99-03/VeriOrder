import assert from "node:assert/strict";
import { test } from "node:test";
import { validateSettings } from "./settings.ts";

const good = { tolerancePct: "10", baselineDays: "3", marketAdapter: "at" };

test("올바른 값은 숫자로 바뀌어 통과한다", () => {
  assert.deepEqual(validateSettings(good), { ok: true, value: { tolerancePct: 10, baselineDays: 3, marketAdapter: "at" } });
});

test("허용 오차는 0과 100 경계까지 받는다", () => {
  assert.equal(validateSettings({ ...good, tolerancePct: "0" }).ok, true);
  assert.equal(validateSettings({ ...good, tolerancePct: "100" }).ok, true);
  assert.equal(validateSettings({ ...good, tolerancePct: "100.1" }).ok, false);
  assert.equal(validateSettings({ ...good, tolerancePct: "-1" }).ok, false);
});

test("기준가 일수는 1~30의 정수만 받는다", () => {
  assert.equal(validateSettings({ ...good, baselineDays: "0" }).ok, false);
  assert.equal(validateSettings({ ...good, baselineDays: "2.5" }).ok, false);
  assert.equal(validateSettings({ ...good, baselineDays: "31" }).ok, false);
});

test("비어 있거나 숫자가 아닌 값과 모르는 어댑터는 거절한다", () => {
  assert.equal(validateSettings({ ...good, tolerancePct: "" }).ok, false);
  assert.equal(validateSettings({ ...good, tolerancePct: "abc" }).ok, false);
  assert.equal(validateSettings({ ...good, marketAdapter: "evil" }).ok, false);
  assert.equal(validateSettings({ tolerancePct: null, baselineDays: null, marketAdapter: null }).ok, false);
});
