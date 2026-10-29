import type { CardResult, CardView } from "../../domain/priceCardFromApi";
import { Icon } from "../../components/Icon";
import { TrendSpark } from "./TrendSpark";
import "./analysis.css";

const won = (n: number) => `${Math.round(n).toLocaleString("ko-KR")}원`;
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
      <p className="deviation" aria-label="편차">
        {pct(result.deviationPct)}
      </p>
      <RangeBar low={result.low} high={result.high} current={agreed} />
      <dl className="figures">
        {agreed !== null && (
          <div>
            <dt>합의 단가</dt>
            <dd>{won(agreed)}</dd>
          </div>
        )}
        <div>
          <dt>기준가 (참고)</dt>
          <dd>{won(result.baseline)}</dd>
        </div>
        <div>
          <dt>권장 범위</dt>
          <dd>
            {won(result.low)} ~ {won(result.high)}
          </dd>
        </div>
      </dl>
      {result.stale && (
        <p className="state state-failed" role="status">
          시세를 못 읽었습니다. 마지막으로 읽은 값({result.stale.lastDate}
          {result.stale.lastValue !== null && `, ${won(result.stale.lastValue)}`})으로 계산했습니다.
        </p>
      )}
    </>
  );
}

// 거래처(사업체)별로 묶어 작은 카드를 나란히 놓는다. 카드 색은 권장 범위 안이면 연한 인디고, 밖이면 연한 빨강이다.
// 근거와 "알 수 없는 것"은 카드에 붙어 있고(FR-038), 느낌표 아이콘을 눌러 작은 글씨로 펼친다.
export function PriceCards({ cards }: { cards: CardView[] }) {
  const byCustomer = new Map<string, CardView[]>();
  for (const c of cards) byCustomer.set(c.customer, [...(byCustomer.get(c.customer) ?? []), c]);
  return (
    <div aria-label="단가 카드">
      {[...byCustomer].map(([customer, group]) => (
        <section key={customer} className="customer-group" aria-label={customer}>
          <h2>{customer}</h2>
          <ul className="cards">
            {group.map((c) => (
              <li key={c.key} className={`price-card price-card-${c.tone}`}>
                <h3>{c.product}</h3>
                <Result result={c.result} agreed={c.agreed} />
                {c.result.kind === "compare" && <TrendSpark points={c.trend} tolerancePct={c.tolerancePct} />}
                {c.unknown.length > 0 && (
                  <details className="why">
                    <summary aria-label="근거와 알 수 없는 것 보기" title="근거와 알 수 없는 것">
                      <span aria-hidden="true">!</span>
                    </summary>
                    <p className="why-basis">
                      <strong>근거</strong> · {c.source}
                      {c.basisDays !== null && ` · 기준가는 최근 ${c.basisDays}일 읽은 값의 평균`} · 받은 시각 {c.receivedAt ? c.receivedAt.slice(0, 10) : "없음"} · {c.unit} 기준
                    </p>
                    <p className="why-unknown">
                      <strong>이 데이터로는 알 수 없는 것</strong> · {c.unknown.join(", ")}
                    </p>
                  </details>
                )}
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
