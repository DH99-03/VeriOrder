import Link from "next/link";
import type { HistoryEvent } from "../../data/mockReview";
import { formatReceivedAt } from "../../domain/inbox";
import { Icon } from "../../components/Icon";
import { currentVersion, diffVersions, type Order } from "../../domain/orders";
import { REQUEST_STATUS_LABEL } from "../../domain/requestLabels";
import { FIELD_LABEL } from "../../domain/review";
import { PanelEsc } from "../approvals/PanelEsc";

const shortId = (id: string) => (id.startsWith("sample-") ? id.slice(7) : id.slice(0, 6));

type RequestLink = { requestId: string; exists: boolean; history: HistoryEvent[] };

// 주문 목록 옆에 뜨는 상세 창: 버전이 시간순으로 어떻게 바뀌었는지 보이고, 요청 기록은 눌러야 펼쳐진다(작은 글씨).
// 이전 버전은 지우지 않고 "대체됨"으로 남는다(FR-014).
export function OrderPanel({ order, requests, closeHref }: { order: Order; requests: RequestLink[]; closeHref: string }) {
  const versions = [...order.versions].sort((a, b) => a.createdAt.localeCompare(b.createdAt));
  const latest = currentVersion(order) ?? versions[versions.length - 1];
  if (!latest) {
    return (
      <aside className="ref-panel order-detail" aria-label={`${order.orderNo} 상세`}>
        <PanelEsc closeHref={closeHref} />
        <p className="muted">{order.orderNo} · {order.customerName}: 버전 기록이 없어요.</p>
      </aside>
    );
  }
  return (
    <aside className="ref-panel order-detail" aria-label={`${order.orderNo} 상세`}>
      <PanelEsc closeHref={closeHref} />
      <header className="order-head">
        <div>
          <h2>{order.orderNo} · {order.customerName}</h2>
          <p className="muted small">담당자가 확인한 뒤 등록된 주문이에요 · 접수 #{shortId(latest.fromRequestId)} · {order.poNumber ?? "발주번호 없음"}</p>
        </div>
        <span className="st st-done"><Icon name="check" />완료</span>
      </header>

      <section className="box-text order-box" aria-label="품목">
        <h3 className="muted">품목</h3>
        <table className="order-table">
          <thead><tr><th scope="col">품목</th><th scope="col" className="num">수량</th><th scope="col">단위</th></tr></thead>
          <tbody>
            {latest.items.map((item) => (
              <tr key={item.productName}><td>{item.productName}</td><td className="num">{item.quantity}</td><td>{item.unit}</td></tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="box-text order-box" aria-label="버전 기록">
        <h3 className="muted">버전 기록</h3>
        <table className="order-table">
          <thead><tr><th scope="col">버전</th><th scope="col">변경</th><th scope="col">시각</th></tr></thead>
          <tbody>
            {[...versions].reverse().map((v, i) => {
              const index = versions.length - 1 - i;
              const changes = index > 0 ? diffVersions(versions[index - 1].items, v.items) : [];
              return (
                <tr key={v.version}>
                  <th scope="row">v{v.version}{v.state === "current" ? "" : " (대체됨)"}</th>
                  <td>
                    {changes.length === 0 ? "등록" : changes.map((c) => (
                      <span key={`${c.productName}-${c.field}`} className="timeline-change">
                        {c.productName} {FIELD_LABEL[c.field]} <del>{c.before ?? "없음"}</del> → <ins>{c.after ?? "없음"}</ins>
                      </span>
                    ))}
                  </td>
                  <td>{formatReceivedAt(v.createdAt)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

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
      <p className="small">
        {/* 시험 자료에는 근거 접수 건이 없는 주문이 있다. 없는 건으로 가면 404라 링크 대신 그렇다고 알린다 */}
        {requests.find((r) => r.requestId === latest.fromRequestId)?.exists ? (
          <Link href={`/inbox/${encodeURIComponent(latest.fromRequestId)}`}>원문 접수 건 보기</Link>
        ) : (
          <span className="muted">원문 접수 건이 시험 자료에 없어요</span>
        )}
      </p>
    </aside>
  );
}
