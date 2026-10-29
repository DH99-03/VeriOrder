// 편차 추이(서버가 계산한 값)를 작은 꺾은선 그림의 좌표로 바꾼다. 값은 다시 계산하지 않고 그림 위치만 정한다.
export type TrendPoint = { day: string; deviationPct: number };

export type TrendShape = {
  line: string; // SVG polyline의 points
  zeroY: number;
  bandTop: number | null; // 허용 오차 +% 위치(회사 설정이 없으면 null)
  bandBottom: number | null;
};

const PAD = 4;

// 위아래 대칭인 범위를 쓴다. 0선이 가운데에 있어 기준가보다 높은지 낮은지가 한눈에 보인다.
export function trendShape(points: readonly TrendPoint[], tolerancePct: number | null, width: number, height: number): TrendShape | null {
  if (points.length < 2) return null;
  const reach = Math.max(...points.map((p) => Math.abs(p.deviationPct)), tolerancePct ?? 0, 1);
  const x = (i: number) => PAD + (i * (width - 2 * PAD)) / (points.length - 1);
  const y = (pct: number) => height / 2 - (pct / reach) * (height / 2 - PAD);
  const round = (n: number) => Math.round(n * 10) / 10;
  return {
    line: points.map((p, i) => `${round(x(i))},${round(y(p.deviationPct))}`).join(" "),
    zeroY: round(y(0)),
    bandTop: tolerancePct === null ? null : round(y(tolerancePct)),
    bandBottom: tolerancePct === null ? null : round(y(-tolerancePct)),
  };
}

// 그림을 못 보는 사람을 위한 글. 처음과 끝 값, 허용 오차 밖에 있던 날 수를 말한다.
export function trendSummary(points: readonly TrendPoint[], tolerancePct: number | null): string | null {
  if (points.length < 2) return null;
  const sign = (n: number) => `${n > 0 ? "+" : ""}${n.toFixed(1)}%`;
  const first = points[0];
  const last = points[points.length - 1];
  const outside = tolerancePct === null ? null : points.filter((p) => Math.abs(p.deviationPct) > tolerancePct).length;
  const tail = outside === null ? "" : outside === 0 ? ` 허용 오차 안에 계속 있었어요.` : ` 허용 오차 밖인 날이 ${outside}일 있었어요.`;
  return `${first.day}부터 ${last.day}까지 ${points.length}일, 편차 ${sign(first.deviationPct)}에서 ${sign(last.deviationPct)}.${tail}`;
}
