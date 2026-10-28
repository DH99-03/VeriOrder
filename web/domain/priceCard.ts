// 단가 카드(S-09)의 계산. 편차와 권장 범위는 코드가 계산하고 LLM은 계산하지 않는다(FR-009, FR-037).
// 기준은 "시장 도매 기준가(참고)"이며 판매가가 아니다. 마진·이익은 계산하지 않는다(CLAUDE.md 6-3).
export type Reading = { date: string; value: number | null; status: "read" | "empty" | "failed"; fetchedAt: string | null };

export type PriceCard =
  | { kind: "ok"; baseline: number; deviationPct: number; low: number; high: number; within: boolean; basedOnDays: number }
  | { kind: "stale"; lastDate: string; lastValue: number; baseline: number; deviationPct: number; low: number; high: number; within: boolean }
  | { kind: "empty" };

const mean = (values: number[]) => values.reduce((sum, v) => sum + v, 0) / values.length;
const readValues = (series: readonly Reading[]) => series.filter((r) => r.status === "read" && r.value !== null);

function figures(agreed: number, baseline: number, tolerancePct: number) {
  const low = baseline * (1 - tolerancePct / 100);
  const high = baseline * (1 + tolerancePct / 100);
  // 허용 오차와 정확히 같은 값은 정상이다(경계 포함, spec Q-4). 부동소수 오차를 피하려고 소수 둘째 자리에서 비교한다.
  const within = round(agreed) >= round(low) && round(agreed) <= round(high);
  return { deviationPct: ((agreed - baseline) / baseline) * 100, low, high, within };
}

const round = (n: number) => Math.round(n * 100) / 100;

// 기준가 = 최근 baselineDays개 읽은 값의 평균. 읽은 값이 하나도 없으면 "자료가 없습니다"(0이 아니다, FR-034).
// 가장 최근 시도가 못 읽음이면 마지막으로 읽은 값으로 계산하고 "못 읽었습니다"를 함께 보인다.
export function priceCard(agreed: number, series: readonly Reading[], baselineDays: number, tolerancePct: number): PriceCard {
  const ok = readValues(series);
  if (ok.length === 0) return { kind: "empty" };
  const recent = ok.slice(-baselineDays);
  const baseline = mean(recent.map((r) => r.value as number));
  const last = ok[ok.length - 1];
  const failedLately = series.length > 0 && series[series.length - 1].status === "failed";
  const base = { baseline, ...figures(agreed, baseline, tolerancePct) };
  return failedLately
    ? { kind: "stale", lastDate: last.date, lastValue: last.value as number, ...base }
    : { kind: "ok", basedOnDays: recent.length, ...base };
}
