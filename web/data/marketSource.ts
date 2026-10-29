import { cache } from "react";
import { cookies } from "next/headers";
import { priceCard } from "../domain/priceCard";
import { commonSettings, distinctPairs, type CardView, type PairRow } from "../domain/priceCardFromApi";
import type { TrendPoint } from "../domain/trendChart";
import { ACCESS_TOKEN_COOKIE } from "../infra/accessTokenCookie";
import { apiUrl } from "../infra/apiOrigin";
import { createSupabaseServer } from "../infra/supabase";
import { inboxMode } from "./inboxSource";
import { getMarketCards, type MarketCard } from "./mockMarket";
import { getSettings } from "./mockPanels";
import { fetchCard } from "./priceCardFetch";
import { timed } from "../infra/perf";

export type AnalysisLoad = { cards: CardView[]; testData: boolean; error: string | null; tolerancePct: number | null; baselineDays: number | null; maxPairs: number | null }; // maxPairs는 쌍이 잘렸을 때만 값이 있다

const MAX_PAIRS = 12; // 쌍마다 서버 함수를 한 번 부른다. 시연 규모(몇 쌍)를 넘기지 않게 막는다
const ROW_LIMIT = 200;
const MOCK_UNKNOWNS = ["등급·산지·규격 차이", "수량 할인·계약 조건", "단위 불일치(원/망 등)"];
const LOAD_FAILED = "단가 카드를 불러오지 못했어요. 잠시 뒤 다시 열어 보세요. 계속되면 관리자에게 알려 주세요.";
const LOGIN_NEEDED = "로그인 정보를 확인하지 못했어요. 다시 로그인한 뒤 열어 주세요.";

// 시험 자료의 편차 추이. 읽은 날마다 그날까지의 값으로 기준가를 내서 서버(domain/price_card.py trend)와 같은 방식으로 만든다.
function mockTrend(card: MarketCard, baselineDays: number, tolerancePct: number): TrendPoint[] {
  return card.series.flatMap((reading, i) => {
    if (reading.status !== "read") return [];
    const result = priceCard(card.agreedPrice, card.series.slice(0, i + 1), baselineDays, tolerancePct);
    return result.kind === "ok" ? [{ day: reading.date, deviationPct: result.deviationPct }] : [];
  });
}

// 시험 자료(가짜)를 같은 카드 모양으로 바꾼다. 계산은 화면 쪽 priceCard가 한다.
function cardFromMock(card: MarketCard, baselineDays: number, tolerancePct: number): CardView {
  const result = priceCard(card.agreedPrice, card.series, baselineDays, tolerancePct);
  const last = [...card.series].reverse().find((r) => r.fetchedAt);
  const view = {
    key: `${card.customer}:${card.product}`,
    customer: card.customer,
    product: card.product,
    unit: card.unit,
    agreed: card.agreedPrice,
    source: card.source,
    receivedAt: last?.fetchedAt ?? null,
    unknown: MOCK_UNKNOWNS,
    tolerancePct,
    baselineDays,
    trend: mockTrend(card, baselineDays, tolerancePct),
  };
  if (result.kind === "empty") {
    return { ...view, tone: "empty", basisDays: baselineDays, result: { kind: "none", message: "시세 자료가 없습니다. 비교하지 않았습니다 (0원이 아닙니다)." } };
  }
  const { baseline, deviationPct, low, high, within } = result;
  const stale = result.kind === "stale" ? { lastDate: result.lastDate, lastValue: result.lastValue } : null;
  return {
    ...view,
    tone: within ? "ok" : "warn",
    basisDays: result.kind === "ok" ? result.basedOnDays : baselineDays,
    result: { kind: "compare", within, deviationPct, baseline, low, high, stale },
  };
}

const requestCard = (token: string) => async (query: string) =>
  timed("price_card.call", async () => fetch(await apiUrl(`/api/price_card?${query}`), { headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: AbortSignal.timeout(20_000) }));

// 분석 화면의 카드. 실제 DB를 쓸 수 있으면 로그인한 사용자의 권한으로 주문이 있는 거래처·품목 쌍을 읽고(경영은 전체, 일반은 본인 주문),
// 쌍마다 서버 함수가 계산한 카드를 받는다. 가짜 자료는 접수함과 같은 조건(inboxMode)에서만 쓴다.
export const loadAnalysis = cache(async (): Promise<AnalysisLoad> => {
  if ((await inboxMode()) === "mock") {
    const settings = getSettings();
    const cards = getMarketCards().map((card) => cardFromMock(card, settings.baselineDays, settings.tolerancePct));
    return { cards, testData: true, error: null, tolerancePct: settings.tolerancePct, baselineDays: settings.baselineDays, maxPairs: null };
  }
  const empty = { cards: [], testData: false, tolerancePct: null, baselineDays: null, maxPairs: null };
  const token = (await cookies()).get(ACCESS_TOKEN_COOKIE)?.value;
  if (!token) return { ...empty, error: LOGIN_NEEDED };

  const supabase = (await createSupabaseServer())!;
  const { data, error } = await timed("analysis.pairs", () => supabase
    .from("price_card_view")
    .select("customer_id,customer_name,product_id,product_name,ordered_at")
    .order("ordered_at", { ascending: false })
    .limit(ROW_LIMIT));
  if (error) return { ...empty, error: LOAD_FAILED };

  // 한 쌍 더 읽어 보아 12쌍을 넘는지 안다. 읽은 줄이 한도(200)에 닿았으면 뒤에 쌍이 더 있을 수 있어 같게 본다
  const rows = (data ?? []) as unknown as PairRow[];
  const pairs = distinctPairs(rows, MAX_PAIRS + 1);
  const truncated = pairs.length > MAX_PAIRS || rows.length >= ROW_LIMIT;
  const request = requestCard(token);
  const cards = await timed("analysis.cards", () => Promise.all(pairs.slice(0, MAX_PAIRS).map((pair) => fetchCard(pair, request))));
  return { cards, testData: false, error: null, ...commonSettings(cards), maxPairs: truncated ? MAX_PAIRS : null };
});
