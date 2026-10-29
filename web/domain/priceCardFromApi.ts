// 서버 함수 GET /api/price_card의 응답(docs/features/analysis-card.md 3장)을 분석 화면 카드 모양으로 바꾼다.
// 편차·권장 범위·기준가는 서버가 계산한 값을 그대로 보인다. 화면에서 다시 계산하지 않는다(FR-009, FR-037).

import { formatReceivedAt } from "./inbox.ts";
import type { TrendPoint } from "./trendChart.ts";

export type CardTone = "ok" | "warn" | "empty";

export type CardResult =
  | {
      kind: "compare";
      within: boolean;
      deviationPct: number;
      baseline: number;
      low: number;
      high: number;
      stale: { lastDate: string; lastValue: number | null } | null; // 가장 최근 시도가 못 읽음이면 마지막으로 읽은 값
    }
  | { kind: "none"; message: string }; // 비교하지 않음(시세 없음, 단위 불일치, 허용 오차 미설정 등)

export type CardView = {
  key: string;
  customer: string;
  product: string;
  unit: string; // 예: "원/kg"
  agreed: number | null; // 기본 단위당 합의 단가
  tone: CardTone;
  result: CardResult;
  source: string;
  receivedAt: string | null;
  basisDays: number | null; // 기준가에 쓴 일수(모르면 null)
  unknown: string[]; // "이 데이터로는 알 수 없는 것"(FR-038)
  tolerancePct: number | null;
  baselineDays: number | null;
  trend: TrendPoint[]; // 서버가 계산한 편차 추이(오래된 날부터). 없으면 빈 배열
};

export type PairRow = { customer_id: string; customer_name: string; product_id: string; product_name: string };

// 서버(domain/price_card.py ALWAYS_UNKNOWN)가 모든 카드에 붙이는 문구. 그 밖의 문구가 비교하지 않은 이유다.
const ALWAYS_UNKNOWN = ["등급·산지·규격 차이", "수량 할인·계약 조건"];
const SOURCE_LABEL: Record<string, string> = { kamis: "식자재 도매 시세(KAMIS)" };

const rec = (value: unknown): Record<string, unknown> | null =>
  typeof value === "object" && value !== null && !Array.isArray(value) ? (value as Record<string, unknown>) : null;
const str = (value: unknown): string | null => (typeof value === "string" && value !== "" ? value : null);
const num = (value: unknown): number | null => {
  const n = typeof value === "number" ? value : typeof value === "string" && value.trim() !== "" ? Number(value) : NaN;
  return Number.isFinite(n) ? n : null;
};

function resultOf(
  baseline: Record<string, unknown> | null,
  assessment: Record<string, unknown> | null,
  market: Record<string, unknown> | null,
  unknown: readonly string[],
): CardResult {
  const base = num(baseline?.value);
  const low = num(assessment?.low);
  const high = num(assessment?.high);
  const deviation = num(assessment?.deviation_pct);
  if (base !== null && low !== null && high !== null && deviation !== null) {
    const failed = market?.status === "failed";
    return {
      kind: "compare",
      within: assessment?.verdict === "normal",
      deviationPct: deviation,
      baseline: base,
      low,
      high,
      stale: failed ? { lastDate: str(baseline?.last_date) ?? "", lastValue: num(market?.value) } : null,
    };
  }
  if (baseline === null && market?.status === "empty") {
    return { kind: "none", message: "시세 자료가 없습니다. 비교하지 않았습니다 (0원이 아닙니다)." };
  }
  const reasons = unknown.filter((u) => !ALWAYS_UNKNOWN.includes(u));
  return { kind: "none", message: reasons.length > 0 ? `비교하지 않았습니다. ${reasons.join(" · ")}` : "비교하지 않았습니다." };
}

function trendOf(value: unknown): TrendPoint[] {
  if (!Array.isArray(value)) return [];
  return value.flatMap((item) => {
    const point = rec(item);
    const day = str(point?.day);
    const deviationPct = num(point?.deviation_pct);
    return day !== null && deviationPct !== null ? [{ day, deviationPct }] : [];
  });
}

// 응답 모양이 기대와 다르면 null이다(화면은 "불러오지 못했어요"로 보인다).
export function cardFromApi(json: unknown): CardView | null {
  const root = rec(json);
  const customer = rec(root?.customer);
  const product = rec(root?.product);
  const customerName = str(customer?.name);
  const productName = str(product?.name);
  if (!root || !customerName || !productName) return null;

  const baseline = rec(root.baseline);
  const assessment = rec(root.assessment);
  const market = rec(root.market);
  const unknown = Array.isArray(root.unknown) ? root.unknown.filter((u): u is string => typeof u === "string") : [];
  const result = resultOf(baseline, assessment, market, unknown);
  const source = str(market?.source);
  return {
    key: `${str(customer?.id) ?? customerName}:${str(product?.id) ?? productName}`,
    customer: customerName,
    product: productName,
    unit: `원/${str(product?.base_unit) ?? "기본 단위"}`,
    agreed: num(rec(root.agreed)?.unit_price_per_base_krw),
    tone: result.kind === "none" ? "empty" : result.within ? "ok" : "warn",
    result,
    source: source ? (SOURCE_LABEL[source] ?? source) : "시세 연결 없음",
    receivedAt: str(market?.fetched_at),
    basisDays: num(baseline?.days_used),
    unknown,
    tolerancePct: num(assessment?.tolerance_pct),
    baselineDays: num(baseline?.days_requested),
    trend: trendOf(root.trend),
  };
}

// 서버가 이 쌍의 카드를 만들지 못했을 때(주문 없음, 환산 불가, 권한 등). 한국어 안내만 보이고 영어 원문은 보이지 않는다.
const PAIR_ERROR: Record<number, string> = {
  404: "이 거래처·품목의 등록된 주문이 없어 비교하지 않았습니다.",
  422: "합의 단가를 기본 단위당으로 바꿀 수 없어 비교하지 않았습니다(수량이나 단가를 확인해 주세요).",
  401: "로그인 정보를 확인하지 못했습니다. 다시 로그인해 주세요.",
  403: "이 계정으로는 단가 카드를 볼 수 없습니다.",
};

export function errorCard(pair: PairRow, status: number): CardView {
  return {
    key: `${pair.customer_id}:${pair.product_id}`,
    customer: pair.customer_name,
    product: pair.product_name,
    unit: "원",
    agreed: null,
    tone: "empty",
    result: { kind: "none", message: PAIR_ERROR[status] ?? "단가 카드를 불러오지 못했습니다. 잠시 뒤 다시 열어 보세요." },
    source: "시세 연결 없음",
    receivedAt: null,
    basisDays: null,
    unknown: [],
    tolerancePct: null,
    baselineDays: null,
    trend: [],
  };
}

// 뷰는 주문 항목마다 한 줄이라 같은 쌍이 여러 번 나온다. 가장 최근 줄(앞쪽)만 남기고 max쌍까지 자른다.
export function distinctPairs(rows: readonly PairRow[], max: number): PairRow[] {
  const seen = new Set<string>();
  const pairs: PairRow[] = [];
  for (const row of rows) {
    const key = `${row.customer_id}:${row.product_id}`;
    if (seen.has(key)) continue;
    seen.add(key);
    pairs.push(row);
    if (pairs.length >= max) break;
  }
  return pairs;
}

// 카드마다 같은 회사 설정이 실려 오므로 처음 값이 있는 카드의 것을 화면 머리글에 쓴다.
export function commonSettings(cards: readonly CardView[]): { tolerancePct: number | null; baselineDays: number | null } {
  return {
    tolerancePct: cards.find((c) => c.tolerancePct !== null)?.tolerancePct ?? null,
    baselineDays: cards.find((c) => c.baselineDays !== null)?.baselineDays ?? null,
  };
}

// 화면 위쪽에 보일 "시세 받은 시각". 카드마다 받은 시각이 다르므로 가장 최근 것을 한국 시간으로 보인다.
// 읽을 수 없는 시각은 건너뛰고, 하나도 없으면 null이다(없는 시각을 지어내지 않는다).
export function latestReceivedAt(cards: readonly Pick<CardView, "receivedAt">[]): string | null {
  const times = cards.map((c) => (c.receivedAt ? Date.parse(c.receivedAt) : Number.NaN)).filter(Number.isFinite);
  return times.length === 0 ? null : formatReceivedAt(new Date(Math.max(...times)).toISOString());
}
