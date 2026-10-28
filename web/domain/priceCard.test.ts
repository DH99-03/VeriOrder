import assert from "node:assert/strict";
import { test } from "node:test";
import { priceCard, type Reading } from "./priceCard.ts";

const read = (date: string, value: number): Reading => ({ date, value, status: "read", fetchedAt: `${date}T00:00:00.000Z` });
const flat = [read("10-24", 1200), read("10-25", 1200), read("10-26", 1200)];

test("기준가는 최근 N일 평균이고 허용 오차와 정확히 같으면 정상이다", () => {
  const card = priceCard(1320, flat, 3, 10);
  assert.equal(card.kind, "ok");
  if (card.kind === "ok") {
    assert.equal(card.baseline, 1200);
    assert.equal(card.within, true); // 경계 1,320은 정상
    assert.equal(Math.round(card.low), 1080);
  }
});

test("허용 오차 밖이면 경고다", () => {
  const card = priceCard(1321, flat, 3, 10);
  assert.equal(card.kind === "ok" && card.within, false);
});

test("편차는 (합의 단가 - 기준가) / 기준가이다", () => {
  const card = priceCard(1260, flat, 3, 10);
  assert.equal(card.kind === "ok" && Math.round(card.deviationPct * 10) / 10, 5);
});

test("읽은 값이 없으면 0이 아니라 자료 없음이다", () => {
  assert.deepEqual(priceCard(1000, [], 3, 10), { kind: "empty" });
  assert.deepEqual(priceCard(1000, [{ date: "10-26", value: null, status: "empty", fetchedAt: null }], 3, 10), { kind: "empty" });
});

test("가장 최근에 못 읽었으면 지난 값으로 계산하고 표시한다", () => {
  const card = priceCard(1200, [...flat, { date: "10-27", value: null, status: "failed", fetchedAt: null }], 3, 10);
  assert.equal(card.kind, "stale");
  if (card.kind === "stale") assert.equal(card.lastDate, "10-26");
});

test("기준가 일수보다 읽은 값이 적으면 있는 값으로 평균한다", () => {
  const card = priceCard(1200, [read("10-26", 1200)], 3, 10);
  assert.equal(card.kind === "ok" && card.basedOnDays, 1);
});
