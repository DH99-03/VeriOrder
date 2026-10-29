import { trendShape, trendSummary, type TrendPoint } from "../../domain/trendChart";

const WIDTH = 200;
const HEIGHT = 44;

// 편차 추이를 작은 꺾은선으로 보인다. 점선은 허용 오차 범위이고 가운데 선이 기준가(편차 0)다.
// 그림만으로 알리지 않고 같은 내용을 글로도 적는다(색·그림을 못 보는 사람, FR-037).
export function TrendSpark({ points, tolerancePct }: { points: readonly TrendPoint[]; tolerancePct: number | null }) {
  const shape = trendShape(points, tolerancePct, WIDTH, HEIGHT);
  const summary = trendSummary(points, tolerancePct);
  if (!shape || !summary) return <p className="trend-text">추이를 그릴 시세 자료가 아직 부족해요.</p>;
  return (
    <figure className="trend">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} aria-hidden="true" focusable="false">
        <line className="trend-zero" x1="0" x2={WIDTH} y1={shape.zeroY} y2={shape.zeroY} />
        {shape.bandTop !== null && shape.bandBottom !== null && (
          <>
            <line className="trend-band" x1="0" x2={WIDTH} y1={shape.bandTop} y2={shape.bandTop} />
            <line className="trend-band" x1="0" x2={WIDTH} y1={shape.bandBottom} y2={shape.bandBottom} />
          </>
        )}
        <polyline className="trend-line" points={shape.line} />
      </svg>
      <figcaption className="trend-text">{summary}</figcaption>
    </figure>
  );
}
