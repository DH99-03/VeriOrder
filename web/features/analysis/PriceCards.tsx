import type { CardResult, CardView } from "../../domain/priceCardFromApi";
import { Icon } from "../../components/Icon";
import { TrendSpark } from "./TrendSpark";
import "./analysis.css";

const won = (n: number) => `${Math.round(n).toLocaleString("ko-KR")}원`;
const num = (n: number) => Math.round(n).toLocaleString("ko-KR");
const pct = (n: number) => `${n > 0 ? "+" : ""}${n.toFixed(1)}%`;

// 권장 범위를 띠로, 현재(합의) 단가를 점으로 보인다. 숫자는 아래 글자로도 있어서 색·위치에만 의존하지 않는다.
function RangeBar({ low, high, current }: { low: number; high: number; current: number | null }) {
  const pad = Math.max((high - low) * 0.35, 1);
  const min = Math.min(low, current ?? low) - pad;
  const max = Math.max(high, current ?? high) + pad;
  const at = (v: number) => `${(((v - min) / (max - min)) * 100).toFixed(1)}%`;
  return (
    <div className="range-bar" aria-hidden="true">
      <span className="range-band" style={{ left: at(low), width: `${(((high - low) / (max - min)) * 100).toFixed(1)}%` }} />
      {current !== null && <span className="range-dot" style={{ left: at(current) }} />}
    </div>
  );
}

function Result({ result, agreed }: { result: CardResult; agreed: number | null }) {
  if (result.kind === "none") {
    return <p className="state state-empty">{result.message}</p>;
  }
  return (
    <>
      <p className={result.within ? "state state-ok" : "state state-warn"}>
        <Icon name={result.within ? "check" : "alert"} />
        {result.within ? "정상 · 권장 범위 안" : "경고 · 권장 범위 밖"}
      </p>
      <p className="deviation" aria-label="편차">{pct(result.deviationPct)}</p>
      <RangeBar low={result.low} high={result.high} current={agreed} />
      <p className="range-line">
        <span>권장 {num(result.low)}–{num(result.high)}원</span>
        {agreed !== null && <span>현재 {num(agreed)}원</span>}
      </p>
      {result.stale && (
        <p className="state state-failed" role="status">
          시세를 못 읽었습니다. 마지막으로 읽은 값({result.stale.lastDate}
          {result.stale.lastValue !== null && `, ${won(result.stale.lastValue)}`})으로 계산했습니다.
        </p>
      )}
    </>
  );
}

// 카드를 한 줄로 나란히 놓는다(거래처 소제목 없이 카드 머리에 거래처와 품목). 카드는 흰 면 + 띠이고 범위 밖만 앰버 면이다.
// 근거와 "알 수 없는 것"은 모든 카드에 붙어 있고(FR-038), 느낌표 줄을 눌러 작은 글씨로 펼친다.
const TONES = 3;
const tone = (name: string) => [...name].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % TONES;

export function PriceCards({ cards }: { cards: CardView[] }) {
  return (
    <ul className="cards" aria-label="단가 카드">
      {cards.map((c) => (
        <li key={c.key} className={`price-card price-card-${c.tone}`}>
          <header className="card-head">
            <span className={`ic-avatar ic-avatar-${tone(c.customer)}`} aria-hidden="true">{c.customer.slice(0, 1)}</span>
            <div>
              <h3>{c.customer}</h3>
              <p className="muted small">{c.product}</p>
            </div>
          </header>
          <Result result={c.result} agreed={c.agreed} />
          {c.unknown.length > 0 && (
            <details className="why">
                      <summary aria-label="근거와 알 수 없는 것 보기" title="근거와 알 수 없는 것">
                        <span aria-hidden="true">!</span> 근거와 알 수 없는 것
                      </summary>
                      <p className="why-basis">
                        <strong>근거</strong> · {c.source}
                        {c.basisDays !== null && ` · 기준가는 최근 ${c.basisDays}일 읽은 값의 평균`} · 받은 시각 {c.receivedAt ? c.receivedAt.slice(0, 10) : "없음"} · {c.unit} 기준
                      </p>
                      <p className="why-unknown">
                        <strong>이 데이터로는 알 수 없는 것</strong> · {c.unknown.join(", ")}
                      </p>
                    {c.result.kind === "compare" && (
                      <>
                        <p className="why-basis"><strong>기준가 (참고)</strong> · {won(c.result.baseline)}</p>
                        <TrendSpark points={c.trend} tolerancePct={c.tolerancePct} />
                      </>
                    )}
                  </details>
          )}
        </li>
      ))}
    </ul>
  );
}
