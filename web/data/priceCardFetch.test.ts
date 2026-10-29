import assert from "node:assert/strict";
import { test } from "node:test";
import type { PairRow } from "../domain/priceCardFromApi.ts";
import { fetchCard } from "./priceCardFetch.ts";

const pair = (c: string, p: string): PairRow => ({ customer_id: c, customer_name: `거래처${c}`, product_id: p, product_name: `상품${p}` });
const okBody = (c: string) => ({
  customer: { id: c, name: `거래처${c}`},
  product: { id: "p", name: "양파", base_unit: "kg" },
  agreed: { unit_price_per_base_krw: "1250.00" },
  baseline: { value: "1200.00", days_used: 3, days_requested: 3 },
  assessment: { verdict: "normal", deviation_pct: "4.2", low: "1080.00", high: "1320.00", tolerance_pct: "10" },
  market: { status: "read", value: "1253", fetched_at: "2026-10-28T00:30:00+00:00", source: "kamis" },
  unknown: [],
});
const json = (status: number, body: unknown) => Promise.resolve(new Response(JSON.stringify(body), { status }));
const messageOf = (card: Awaited<ReturnType<typeof fetchCard>>) => (card.result.kind === "none" ? card.result.message : "");

test("한 쌍만 404여도 나머지 쌍의 카드는 정상으로 나온다", async () => {
  const request = (query: string) => (query.includes("customer_id=bad") ? json(404, {}) : json(200, okBody("c-1")));
  const cards = await Promise.all([pair("c-1", "a"), pair("bad", "a"), pair("c-1", "b")].map((p) => fetchCard(p, request)));
  assert.deepEqual(cards.map((c) => c.result.kind), ["compare", "none", "compare"]);
  assert.match(messageOf(cards[1]), /등록된 주문이 없어/);
});

test("서버가 주는 상태 코드마다 정해 둔 한국어 안내가 나오고 영어 원문은 없다", async () => {
  for (const status of [401, 403, 404, 422, 500, 502]) {
    const card = await fetchCard(pair("c", "p"), () => json(status, { error: "internal server error" }));
    assert.equal(card.tone, "empty");
    assert.doesNotMatch(messageOf(card), /[A-Za-z]{4,}/, String(status));
  }
});

test("상태 코드마다 다른 안내가 나온다(권한 오류를 주문 없음으로 뭉개지 않는다)", async () => {
  const expected: Record<number, RegExp> = { 401: /다시 로그인/, 403: /볼 수 없/, 404: /등록된 주문이 없어/, 422: /바꿀 수 없어/, 500: /불러오지 못했습니다/ };
  for (const [status, pattern] of Object.entries(expected)) {
    assert.match(messageOf(await fetchCard(pair("c", "p"), () => json(Number(status), {}))), pattern, status);
  }
});

test("네트워크 오류와 깨진 응답은 던지지 않고 안내 카드가 된다", async () => {
  const thrown = await fetchCard(pair("c", "p"), () => Promise.reject(new Error("socket hang up")));
  const garbled = await fetchCard(pair("c", "p"), () => Promise.resolve(new Response("<html>", { status: 200 })));
  const wrongShape = await fetchCard(pair("c", "p"), () => json(200, { nothing: true }));
  for (const card of [thrown, garbled, wrongShape]) assert.equal(card.result.kind, "none");
  assert.doesNotMatch(messageOf(thrown), /socket/);
});

test("요청 주소에 거래처와 품목 id가 들어간다", async () => {
  let seen = "";
  await fetchCard(pair("c-9", "p-7"), (query) => ((seen = query), json(404, {})));
  assert.equal(seen, "customer_id=c-9&product_id=p-7");
});
