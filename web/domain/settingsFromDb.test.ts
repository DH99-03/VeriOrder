import assert from "node:assert/strict";
import { test } from "node:test";
import { settingsFromDb, settingsToDb } from "./settingsFromDb.ts";

test("DB 값은 화면 값으로 바뀌고 numeric 문자열도 숫자가 된다", () => {
  assert.deepEqual(settingsFromDb({ tolerance_pct: "10.5", baseline_days: 3, market_adapter: "kamis" }), {
    tolerancePct: 10.5,
    baselineDays: 3,
    marketAdapter: "at",
  });
});

test("입력하지 않은 숫자는 지어내지 않고 빈 값으로 둔다", () => {
  const view = settingsFromDb({ tolerance_pct: null, baseline_days: null, market_adapter: null });
  assert.equal(view.tolerancePct, null);
  assert.equal(view.baselineDays, null);
});

test("고르지 않았거나 모르는 시세 출처는 식자재 도매 시세로 보인다", () => {
  assert.equal(settingsFromDb({ tolerance_pct: 10, baseline_days: 3, market_adapter: null }).marketAdapter, "at");
  assert.equal(settingsFromDb({ tolerance_pct: 10, baseline_days: 3, market_adapter: "unknown" }).marketAdapter, "at");
});

test("화면의 식자재 도매 시세는 서버가 찾는 출처 이름(kamis)으로 저장된다", () => {
  assert.equal(settingsToDb({ tolerancePct: 10, baselineDays: 3, marketAdapter: "at" }).market_adapter, "kamis");
});

test("저장한 값을 다시 읽으면 같은 화면 값이 된다", () => {
  for (const marketAdapter of ["at", "metalcharts", "none"] as const) {
    const value = { tolerancePct: 7, baselineDays: 5, marketAdapter };
    assert.deepEqual(settingsFromDb(settingsToDb(value)), value);
  }
});
