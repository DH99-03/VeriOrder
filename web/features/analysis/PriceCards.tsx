import { priceCard, type PriceCard } from "../../domain/priceCard";
import type { MarketCard } from "../../data/mockMarket";
import "./analysis.css";

const won = (n: number) => `${Math.round(n).toLocaleString("ko-KR")}원`;
const pct = (n: number) => `${n > 0 ? "+" : ""}${n.toFixed(1)}%`;

// 알 수 없는 것은 모든 카드에 보인다(FR-038). 단가를 바꾸자는 말은 하지 않는다.
const UNKNOWNS = ["등급·산지·규격 차이", "수량 할인·계약 조건", "단위 불일치(원/망 등)"];

function Result({ card, agreed }: { card: PriceCard; agreed: number }) {
  if (card.kind === "empty") {
    return <p className="state state-empty">시세 자료가 없습니다. 비교하지 않았습니다 (0원이 아닙니다).</p>;
  }
  return (
    <>
      <p className={card.within ? "state state-ok" : "state state-warn"}>{card.within ? "정상 · 권장 범위 안" : "경고 · 권장 범위 밖"}</p>
      <p className="deviation" aria-label="편차">
        {pct(card.deviationPct)}
      </p>
      <dl className="figures">
        <div>
          <dt>합의 단가</dt>
          <dd>{won(agreed)}</dd>
        </div>
        <div>
          <dt>기준가 (참고)</dt>
          <dd>{won(card.baseline)}</dd>
        </div>
        <div>
          <dt>권장 범위</dt>
          <dd>
            {won(card.low)} ~ {won(card.high)}
          </dd>
        </div>
      </dl>
      {card.kind === "stale" && (
        <p className="state state-failed" role="status">
          시세를 못 읽었습니다. 마지막으로 읽은 값({card.lastDate}, {won(card.lastValue)})으로 계산했습니다.
        </p>
      )}
    </>
  );
}

// 거래처(사업체)별로 묶어 작은 카드를 나란히 놓는다. 카드 색은 권장 범위 안이면 연한 인디고, 밖이면 연한 빨강이다.
// 근거와 "알 수 없는 것"은 모든 카드에 붙어 있고(FR-038), 느낌표 아이콘을 눌러 작은 글씨로 펼친다.
export function PriceCards({ cards, baselineDays, tolerancePct }: { cards: MarketCard[]; baselineDays: number; tolerancePct: number }) {
  const byCustomer = new Map<string, MarketCard[]>();
  for (const c of cards) byCustomer.set(c.customer, [...(byCustomer.get(c.customer) ?? []), c]);
  return (
    <div aria-label="단가 카드">
      {[...byCustomer].map(([customer, group]) => (
        <section key={customer} className="customer-group" aria-label={customer}>
          <h2>{customer}</h2>
          <ul className="cards">
            {group.map((c) => {
              const result = priceCard(c.agreedPrice, c.series, baselineDays, tolerancePct);
              const last = [...c.series].reverse().find((r) => r.fetchedAt);
              const tone = result.kind === "empty" ? "empty" : result.within ? "ok" : "warn";
              return (
                <li key={c.product} className={`price-card price-card-${tone}`}>
                  <h3>{c.product}</h3>
                  <Result card={result} agreed={c.agreedPrice} />
                  <details className="why">
                    <summary aria-label="근거와 알 수 없는 것 보기" title="근거와 알 수 없는 것">
                      <span aria-hidden="true">!</span>
                    </summary>
                    <p className="why-basis">
                      <strong>근거</strong> · {c.source} · 기준가는 최근 {result.kind === "ok" ? result.basedOnDays : baselineDays}일 읽은 값의 평균 · 받은 시각{" "}
                      {last?.fetchedAt ? last.fetchedAt.slice(0, 10) : "없음"} · {c.unit} 기준
                    </p>
                    <p className="why-unknown">
                      <strong>이 데이터로는 알 수 없는 것</strong> · {UNKNOWNS.join(", ")}
                    </p>
                  </details>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
    </div>
  );
}
