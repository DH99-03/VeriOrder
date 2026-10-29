import assert from "node:assert/strict";
import { test } from "node:test";
import { formatReceivedAt } from "./inbox.ts";
import { cardFromApi, commonSettings, distinctPairs, errorCard, latestReceivedAt, type PairRow } from "./priceCardFromApi.ts";

// 서버가 실제로 주는 모양(entrypoints/price_card.py card_to_dict): 금액은 소수 둘째 자리 문자열, 편차는 소수 첫째 자리 문자열
const response = (over: Record<string, unknown> = {}) => ({
  customer: { id: "c-1", name: "가상식당" },
  product: { id: "p-1", name: "양파", base_unit: "kg" },
  basis: "시장 도매 기준가(참고)",
  agreed: { unit_price_per_base_krw: "1250.00", order_no: "SO-000001", ordered_at: "2026-10-28T01:00:00+00:00" },
  baseline: { value: "1200.00", days_used: 3, days_requested: 3, last_date: "2026-10-27", enough: true },
  assessment: { verdict: "normal", verdict_label: "정상", deviation_pct: "4.2", low: "1080.00", high: "1320.00", tolerance_pct: "10" },
  trend: [],
  market: { status: "read", status_label: "읽음", message: "", value: "1253", as_of: "2026-10-27", fetched_at: "2026-10-28T00:30:00+00:00", source: "kamis", unit: "kg" },
  unknown: ["등급·산지·규격 차이", "수량 할인·계약 조건"],
  note: "",
  ...over,
});

test("정상 카드는 서버가 계산한 값을 그대로 보인다(화면에서 다시 계산하지 않는다)", () => {
  const card = cardFromApi(response());
  assert.ok(card);
  assert.equal(card.tone, "ok");
  assert.deepEqual(card.result, { kind: "compare", within: true, deviationPct: 4.2, baseline: 1200, low: 1080, high: 1320, stale: null });
  assert.equal(card.agreed, 1250);
  assert.equal(card.unit, "원/kg");
  assert.equal(card.source, "식자재 도매 시세(KAMIS)");
  assert.equal(card.basisDays, 3);
  assert.deepEqual([card.tolerancePct, card.baselineDays], [10, 3]);
});

test("경고 판정은 경고 색으로 보이고 편차 부호가 남는다", () => {
  const card = cardFromApi(response({ assessment: { verdict: "warning", verdict_label: "경고", deviation_pct: "-25.0", low: "1080.00", high: "1320.00", tolerance_pct: "10" } }));
  assert.ok(card);
  assert.equal(card.tone, "warn");
  assert.equal(card.result.kind === "compare" && card.result.within, false);
  assert.equal(card.result.kind === "compare" && card.result.deviationPct, -25);
});

test("판정은 서버 글자(normal)로만 정한다. 같은 값이어도 warning이면 경고다", () => {
  const edge = cardFromApi(response({ assessment: { verdict: "warning", deviation_pct: "10.0", low: "1080.00", high: "1320.00", tolerance_pct: "10" } }));
  assert.equal(edge?.tone, "warn");
});

test("시세를 못 읽었으면 마지막으로 읽은 값으로 계산했다고 함께 보인다", () => {
  const card = cardFromApi(response({ market: { status: "failed", status_label: "못 읽음", message: "못 읽었습니다", value: "1253", as_of: "2026-10-27", fetched_at: null, source: "kamis", unit: "kg" } }));
  assert.ok(card && card.result.kind === "compare");
  assert.deepEqual(card.result.stale, { lastDate: "2026-10-27", lastValue: 1253 });
});

test("시세 자료가 없으면 0원이 아니라 자료가 없다고 보이고 비교하지 않는다", () => {
  const card = cardFromApi(response({ baseline: null, assessment: null, market: { status: "empty", status_label: "내용 없음", message: "자료가 없습니다", value: null, as_of: null, fetched_at: null, source: "kamis", unit: "kg" }, unknown: ["등급·산지·규격 차이", "수량 할인·계약 조건", "시세 자료 없음"] }));
  assert.ok(card);
  assert.equal(card.tone, "empty");
  assert.deepEqual(card.result, { kind: "none", message: "시세 자료가 없습니다. 비교하지 않았습니다 (0원이 아닙니다)." });
});

test("단위 불일치나 허용 오차 미설정은 비교하지 않은 이유를 서버 문구 그대로 보인다", () => {
  const mismatch = cardFromApi(response({ baseline: null, assessment: null, unknown: ["등급·산지·규격 차이", "수량 할인·계약 조건", "단위 불일치(환산 값이 없어 비교하지 않음)"] }));
  assert.deepEqual(mismatch?.result, { kind: "none", message: "비교하지 않았습니다. 단위 불일치(환산 값이 없어 비교하지 않음)" });
  const noTolerance = cardFromApi(response({ assessment: null, unknown: ["등급·산지·규격 차이", "수량 할인·계약 조건", "허용 오차 미설정(회사 설정)"] }));
  assert.equal(noTolerance?.result.kind, "none");
  assert.match(noTolerance?.result.kind === "none" ? noTolerance.result.message : "", /허용 오차 미설정/);
});

test("시세 연결이 없으면 출처를 시세 연결 없음으로 보인다", () => {
  const card = cardFromApi(response({ market: { status: "empty", message: "자료가 없습니다", value: null, as_of: null, fetched_at: null, source: null, unit: null }, baseline: null, assessment: null }));
  assert.equal(card?.source, "시세 연결 없음");
});

test("응답 모양이 기대와 다르면 null이다(화면이 깨지지 않는다)", () => {
  assert.equal(cardFromApi(null), null);
  assert.equal(cardFromApi("nope"), null);
  assert.equal(cardFromApi({}), null);
  assert.equal(cardFromApi(response({ customer: { id: "c" } })), null);
  const garbled = cardFromApi(response({ baseline: { value: "abc" }, assessment: { verdict: "normal", low: "x" }, unknown: "문자열" }));
  assert.equal(garbled?.result.kind, "none");
  assert.deepEqual(garbled?.unknown, []);
});

const pair = (c: string, p: string): PairRow => ({ customer_id: c, customer_name: `거래처${c}`, product_id: p, product_name: `상품${p}` });

test("같은 거래처·품목은 가장 최근 줄 하나만 남고 최대 개수에서 자른다", () => {
  const rows = [pair("1", "a"), pair("1", "b"), pair("1", "a"), pair("2", "a"), pair("3", "a")];
  assert.deepEqual(distinctPairs(rows, 10).map((r) => `${r.customer_id}${r.product_id}`), ["1a", "1b", "2a", "3a"]);
  assert.equal(distinctPairs(rows, 2).length, 2);
  assert.deepEqual(distinctPairs([], 5), []);
});

test("서버가 카드를 만들지 못한 쌍은 한국어 안내 카드로 보이고 영어 원문이 없다", () => {
  for (const status of [404, 422, 401, 403, 500, 502]) {
    const card = errorCard(pair("1", "a"), status);
    assert.equal(card.tone, "empty");
    assert.equal(card.result.kind, "none");
    const message = card.result.kind === "none" ? card.result.message : "";
    assert.match(message, /[가-힣]/);
    assert.doesNotMatch(message, /[A-Za-z]{4,}/);
  }
  const notFound = errorCard(pair("1", "a"), 404).result;
  assert.match(notFound.kind === "none" ? notFound.message : "", /등록된 주문이 없어/);
});

test("회사 설정은 값이 있는 첫 카드에서 가져오고 없으면 null이다", () => {
  const withSettings = cardFromApi(response());
  const without = errorCard(pair("1", "a"), 404);
  assert.deepEqual(commonSettings([without, withSettings!]), { tolerancePct: 10, baselineDays: 3 });
  assert.deepEqual(commonSettings([without]), { tolerancePct: null, baselineDays: null });
});

test("서버의 편차 추이는 그대로 담고, 깨진 줄은 건너뛴다", () => {
  const trend = [
    { day: "2026-10-26", baseline: "1200.00", deviation_pct: "4.2" },
    { day: "2026-10-27", baseline: "1210.00", deviation_pct: "3.3" },
    { day: "", baseline: "1", deviation_pct: "1" },
    { day: "2026-10-28", baseline: "1", deviation_pct: "abc" },
  ];
  assert.deepEqual(cardFromApi(response({ trend }))?.trend, [
    { day: "2026-10-26", deviationPct: 4.2 },
    { day: "2026-10-27", deviationPct: 3.3 },
  ]);
  assert.deepEqual(cardFromApi(response({ trend: "nope" }))?.trend, []);
  assert.deepEqual(errorCard(pair("1", "a"), 404).trend, []);
});

const at = (receivedAt: string | null) => ({ receivedAt });

test("화면 위쪽에는 카드들 중 가장 최근에 받은 시세 시각을 한국 시간으로 보인다", () => {
  const latest = latestReceivedAt([at("2026-10-29T01:19:00+00:00"), at("2026-10-29T03:30:00+00:00"), at(null), at("2026-10-28T23:00:00+00:00")]);
  assert.equal(latest, formatReceivedAt("2026-10-29T03:30:00+00:00"));
});

test("받은 시각이 하나도 없으면 null이다(없는 시각을 지어내지 않는다)", () => {
  assert.equal(latestReceivedAt([at(null), at(null)]), null);
  assert.equal(latestReceivedAt([]), null);
});

test("읽을 수 없는 시각 글자는 건너뛰고 읽을 수 있는 것 중에서 고른다", () => {
  assert.equal(latestReceivedAt([at("읽을 수 없음"), at("2026-10-29T01:19:00+00:00")]), formatReceivedAt("2026-10-29T01:19:00+00:00"));
});
