import Link from "next/link";
import type { HistoryEvent } from "../../data/mockReview";
import { formatReceivedAt } from "../../domain/inbox";
import { currentVersion, diffVersions, type Order } from "../../domain/orders";
import { REQUEST_STATUS_LABEL } from "../../domain/requestLabels";
import { FIELD_LABEL } from "../../domain/review";
import { PanelEsc } from "../approvals/PanelEsc";

type RequestLink = { requestId: string; exists: boolean; history: HistoryEvent[] };

// 주문 목록 옆에 뜨는 상세 창: 버전이 시간순으로 어떻게 바뀌었는지 보이고, 요청 기록은 눌러야 펼쳐진다(작은 글씨).
// 이전 버전은 지우지 않고 "대체됨"으로 남는다(FR-014).
export function OrderPanel({ order, requests, closeHref }: { order: Order; requests: RequestLink[]; closeHref: string }) {
  const versions = [...order.versions].sort((a, b) => a.createdAt.localeCompare(b.createdAt));
  return (
    <aside className="ref-panel" aria-label={`${order.orderNo} 상세`}>
      <PanelEsc closeHref={closeHref} />
      <div className="ref-head">
        <strong>주문 상세</strong>
        <Link href={closeHref} scroll={false} className="button-quiet">
          닫기 <kbd>Esc</kbd>
        </Link>
      </div>
      <h2>{order.orderNo}</h2>
      <p className="muted small">
        {order.customerName} · {order.poNumber ?? "발주번호 없음"} · 현재 버전 {currentVersion(order)?.version}
      </p>

      <h3>버전 변화 (시간순)</h3>
      <ol className="timeline">
        {versions.map((v, i) => {
          const changes = i > 0 ? diffVersions(versions[i - 1].items, v.items) : [];
          const request = requests.find((r) => r.requestId === v.fromRequestId);
          return (
            <li key={v.version} className={v.state === "current" ? "timeline-current" : undefined}>
              <p className="timeline-head">
                <strong>버전 {v.version}</strong>{" "}
                <span className={v.state === "current" ? "chip chip-status" : "chip"}>{v.state === "current" ? "현재" : "대체됨"}</span>{" "}
                <span className="muted small">{formatReceivedAt(v.createdAt)}</span>
              </p>
              <ul className="timeline-items">
                {v.items.map((item) => (
                  <li key={item.productName}>
                    {item.productName} · {item.quantity} {item.unit} · 단가 {item.unitPrice ?? "없음"}
                  </li>
                ))}
              </ul>
              {changes.length > 0 && (
                <p className="small">
                  <strong>달라진 곳</strong>{" "}
                  {changes.map((c) => (
                    <span key={`${c.productName}-${c.field}`} className="timeline-change">
                      {c.productName} {FIELD_LABEL[c.field]} <del>{c.before ?? "없음"}</del> → <ins>{c.after ?? "없음"}</ins>
                    </span>
                  ))}
                </p>
              )}
              <p className="small">
                {request?.exists ? (
                  <Link href={`/inbox/${encodeURIComponent(v.fromRequestId)}`}>근거 접수 건 보기 ↗</Link>
                ) : (
                  <span className="muted">근거 접수 건 {v.fromRequestId} (시험 자료에 없음)</span>
                )}
              </p>
            </li>
          );
        })}
      </ol>

      <details className="history-fold">
        <summary>
          요청 기록 보기 <span className="muted">(추가만 되고 고칠 수 없어요)</span>
        </summary>
        {requests.every((r) => r.history.length === 0) ? (
          <p>연결된 요청 기록이 없습니다.</p>
        ) : (
          requests.map((r) => (
            <div key={r.requestId}>
              <p>
                <strong>접수 건 {r.requestId}</strong>
              </p>
              <ol>
                {r.history.map((e, i) => (
                  <li key={i}>
                    {formatReceivedAt(e.at)} · {e.from ? `${REQUEST_STATUS_LABEL[e.from]} → ` : ""}
                    <strong>{REQUEST_STATUS_LABEL[e.to]}</strong> · {e.actor} · {e.note}
                  </li>
                ))}
              </ol>
            </div>
          ))
        )}
      </details>
    </aside>
  );
}
