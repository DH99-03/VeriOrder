import { formatReceivedAt } from "../../domain/inbox";
import { REQUEST_STATUS_LABEL } from "../../domain/requestLabels";
import { diffLines, FIELD_LABEL, type ReviewDetail } from "../../domain/review";
import type { HistoryEvent } from "../../data/mockReview";
import { rejectRequest } from "./actions";

export function VerdictBanner({ verdict }: { verdict: ReviewDetail["verdict"] }) {
  if (verdict.kind === "new") return <p className="verdict">판정: 새 주문으로 보입니다.</p>;
  if (verdict.kind === "duplicate") {
    return <p className="verdict">판정: 중복입니다. 주문 {verdict.orderNo}과 같은 내용이라 새 주문을 만들지 않습니다.</p>;
  }
  return (
    <p className="verdict">
      판정: 수정 메일입니다. 주문 {verdict.orderNo}에 이어집니다. 판정만 하며, 새 버전은 승인해야 만들어집니다.
    </p>
  );
}

// shortcut: IA의 S-04 "변경 전후 탭"을 같은 화면의 구역으로 둔다. 탭 키 순서와 사용성을 확인한 뒤 탭으로 바꿀지 정한다.
export function RevisionCompare({ detail }: { detail: ReviewDetail }) {
  if (detail.verdict.kind !== "revision") return null;
  const changes = diffLines(detail.verdict.before, detail.lines);
  return (
    <section aria-labelledby="compare-title" className="compare">
      <h2 id="compare-title">변경 전후</h2>
      {changes.length === 0 ? (
        <p>바뀐 값이 없습니다.</p>
      ) : (
        <ul>
          {changes.map((c) => (
            <li key={`${c.productName}-${c.field}`}>
              <strong>{c.productName} · {FIELD_LABEL[c.field]}</strong>: <del>{c.before ?? "없음"}</del> → <ins>{c.after}</ins>
            </li>
          ))}
        </ul>
      )}
      <p className="muted">이전 값은 지우지 않고 승인하면 &ldquo;대체됨&rdquo;으로 남습니다. 원문에 없는 칸은 그대로 둡니다.</p>
    </section>
  );
}

export function RejectForm({ id }: { id: string }) {
  return (
    <form action={rejectRequest} className="reject">
      <input type="hidden" name="id" value={id} />
      <label htmlFor="reason">반려 사유 (필수)</label>
      <textarea id="reason" name="reason" rows={2} required />
      <button type="submit" className="button-quiet reject-button">반려</button>
    </form>
  );
}

export function HistoryList({ events }: { events: HistoryEvent[] }) {
  return (
    <section aria-labelledby="history-title" className="history">
      <h2 id="history-title">처리 기록 <span className="muted">(추가만 되고 고칠 수 없습니다)</span></h2>
      <ol>
        {events.map((e, i) => (
          <li key={i}>
            <span className="muted">{formatReceivedAt(e.at)}</span> ·{" "}
            {e.from ? `${REQUEST_STATUS_LABEL[e.from]} → ` : ""}
            <strong>{REQUEST_STATUS_LABEL[e.to]}</strong> · {e.actor} · {e.note}
          </li>
        ))}
      </ol>
    </section>
  );
}
