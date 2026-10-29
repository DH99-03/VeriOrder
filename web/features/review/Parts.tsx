import { formatReceivedAt } from "../../domain/inbox";
import { REQUEST_STATUS_LABEL } from "../../domain/requestLabels";
import type { ReviewDetail } from "../../domain/review";
import type { HistoryEvent } from "../../data/mockReview";

// 판정(신규/수정/중복)에는 근거를 붙인다. 근거가 약하면 AI 단계가 "확인 필요"로 올라와 담당자가 확인한다.
export function VerdictBanner({ verdict, basis, low }: { verdict: ReviewDetail["verdict"]; basis?: string; low?: boolean }) {
  const why = basis ? ` (근거: ${basis})` : "";
  if (low) return <p className="verdict">판정 확신 낮음{why}. 담당자가 확인해 주세요.</p>;
  if (verdict.kind === "unknown") return <p className="verdict">신규·수정 판정은 저장되어 있지 않아요. 원문과 추출값을 직접 확인해 주세요.</p>;
  if (verdict.kind === "new") return <p className="verdict">판정: 새 주문이에요{why}.</p>;
  if (verdict.kind === "duplicate") return <p className="verdict">판정: 중복이에요{why}. 주문 {verdict.orderNo}과 같은 내용이라 새 주문을 만들지 않아요.</p>;
  return <p className="verdict">판정: 수정 메일이에요{why}. 주문 {verdict.orderNo}에 이어져요. 승인해야 새 버전이 만들어져요.</p>;
}

export function HistoryList({ events }: { events: HistoryEvent[] }) {
  return (
    <section aria-labelledby="history-title" className="panel history">
      <h2 id="history-title">처리 기록 <span className="muted">(추가만 되고 고칠 수 없어요)</span></h2>
      {events.length === 0 ? (
        <p className="muted">아직 처리 기록이 없어요. 상태가 바뀌면 한 줄씩 쌓여요.</p>
      ) : (
        <ol>
          {events.map((e, i) => (
            <li key={i}>
              <span className="muted">{formatReceivedAt(e.at)}</span> · {e.from ? `${REQUEST_STATUS_LABEL[e.from]} → ` : ""}
              <strong>{REQUEST_STATUS_LABEL[e.to]}</strong> · {e.actor} · {e.note}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
