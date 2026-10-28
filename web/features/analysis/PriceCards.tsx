import { priceCard, type PriceCard } from "../../domain/priceCard";
import type { MarketCard } from "../../data/mockMarket";
import "./analysis.css";

const won = (n: number) => `${Math.round(n).toLocaleString("ko-KR")}원`;
const pct = (n: number) => `${n > 0 ? "+" : ""}${n.toFixed(1)}%`;

// 알 수 없는 것은 모든 카드에 보인다(FR-038). 단가를 바꾸자는 말은 하지 않는다.
const UNKNOWNS = ["등급·산지·규격 차이", "수량 할인·계약 조건", "단위 불일치(원/망 등)"];

function Result({ card, agreed, unit }: { card: PriceCard; agreed: number; unit: string }) {
  if (card.kind === "empty") {
    return <p className="state state-empty">시세 자료가 없습니다. 비교하지 않았습니다 (0원이 아닙니다).</p>;
  }
  return (
    <>
      {card.kind === "stale" && (
        <p className="state state-failed" role="status">
          시세를 못 읽었습니다. 마지막으로 읽은 값({card.lastDate}, {won(card.lastValue)})으로 계산했습니다.
        </p>
      )}
      <dl className="figures">
        <div>
          <dt>시장 도매 기준가 (참고)</dt>
          <dd>{won(card.baseline)}</dd>
        </div>
        <div>
          <dt>합의 단가</dt>
          <dd>{won(agreed)}</dd>
        </div>
        <div>
          <dt>편차</dt>
          <dd>{pct(card.deviationPct)}</dd>
        </div>
        <div>
          <dt>권장 범위</dt>
          <dd>
            {won(card.low)} ~ {won(card.high)}
          </dd>
        </div>
      </dl>
      <p className={card.within ? "state state-ok" : "state state-warn"}>
        {card.within ? "정상: 권장 범위 안입니다" : "경고: 권장 범위 밖입니다"}
        <span className="muted"> ({unit} 기준 · 판단은 담당자가 합니다. 단가를 자동으로 바꾸지 않습니다)</span>
      </p>
    </>
  );
}

export function PriceCards({ cards, baselineDays, tolerancePct }: { cards: MarketCard[]; baselineDays: number; tolerancePct: number }) {
  return (
    <ul className="cards" aria-label="단가 카드">
      {cards.map((c) => {
        const result = priceCard(c.agreedPrice, c.series, baselineDays, tolerancePct);
        const last = [...c.series].reverse().find((r) => r.fetchedAt);
        return (
          <li key={`${c.customer}-${c.product}`} className="panel">
            <h2>
              {c.customer} · {c.product}
            </h2>
            <Result card={result} agreed={c.agreedPrice} unit={c.unit} />
            <p className="muted">
              근거: {c.source} · 기준가는 최근 {result.kind === "ok" ? result.basedOnDays : baselineDays}일 읽은 값의 평균 · 받은 시각{" "}
              {last?.fetchedAt ? last.fetchedAt.slice(0, 10) : "없음"}
            </p>
            <p className="muted">이 데이터로는 알 수 없는 것: {UNKNOWNS.join(", ")}</p>
          </li>
        );
      })}
    </ul>
  );
}
