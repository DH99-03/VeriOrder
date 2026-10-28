import Link from "next/link";
import { formatReceivedAt, } from "../../domain/inbox";
import { currentVersion, diffVersions, type Order } from "../../domain/orders";
import { FIELD_LABEL } from "../../domain/review";
import type { HistoryEvent } from "../../data/mockReview";
import { REQUEST_STATUS_LABEL } from "../../domain/requestLabels";
import "./orders.css";

// 접수함 목록과 같은 표 모양: 가로선만, 한 줄에 주문 하나. 줄 어디를 눌러도 상세로 간다(주문번호 링크가 줄 전체를 덮는다).
export function OrderList({ orders, selectedId, query }: { orders: Order[]; selectedId?: string; query?: string }) {
  if (orders.length === 0) return <p className="empty">아직 등록된 주문이 없습니다. 접수함에서 확인·승인하면 여기에 생깁니다.</p>;
  return (
    <div className="card order-card">
      <table className="table table-list order-table">
        <thead>
          <tr>
            <th>주문번호</th>
            <th>거래처</th>
            <th>발주번호</th>
            <th>품목</th>
            <th>수량·단위</th>
            <th>버전</th>
            <th>최근 등록</th>
          </tr>
        </thead>
        <tbody>
          {orders.map((order) => {
            const current = currentVersion(order);
            const first = current?.items[0];
            const more = (current?.items.length ?? 0) - 1;
            return (
              <tr key={order.id} aria-selected={order.id === selectedId}>
                <td data-label="주문번호">
                  <Link href={`/orders?${new URLSearchParams({ ...(query ? { q: query } : {}), o: order.id })}`} scroll={false} className="row-link">
                    {order.orderNo}
                  </Link>
                </td>
                <td data-label="거래처">{order.customerName}</td>
                <td data-label="발주번호">{order.poNumber ?? <span className="muted">없음</span>}</td>
                <td data-label="품목">
                  {first?.productName ?? <span className="muted">-</span>}
                  {more > 0 && <span className="muted"> 외 {more}건</span>}
                </td>
                <td data-label="수량·단위">{first ? `${first.quantity} ${first.unit}` : ""}</td>
                <td data-label="버전">
                  <span className={order.versions.length > 1 ? "ai-pill" : "status-bar status-done"}>
                    {order.versions.length > 1 ? `버전 ${current?.version} · 수정 반영` : "버전 1"}
                  </span>
                </td>
                <td data-label="최근 등록" className="nowrap">{current ? formatReceivedAt(current.createdAt) : "-"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

type RequestLink = { requestId: string; exists: boolean; history: HistoryEvent[] };

// 버전마다 값, 만든 접수 건, 앞 버전과 달라진 곳을 보인다. 이전 버전은 지우지 않고 "대체됨"으로 남는다(FR-014).
export function OrderDetail({ order, requests }: { order: Order; requests: RequestLink[] }) {
  const versions = [...order.versions].sort((a, b) => b.version - a.version);
  const [latest, previous] = versions;
  const latestChanges = previous ? diffVersions(previous.items, latest.items) : [];
  const source = requests.find((r) => r.requestId === latest.fromRequestId);
  return (
    <div>
      <section className="panel pinned" aria-label="근거 메일과 변경 이력 요약">
        <strong>근거 메일 + 변경 이력 요약</strong>
        <p>
          {source?.exists ? <Link href={`/inbox/${encodeURIComponent(latest.fromRequestId)}`}>근거 메일(접수 건) 보기 ↗</Link> : `근거 접수 건 ${latest.fromRequestId} (시험 자료에 없음)`}
          {" · "}
          {latestChanges.length > 0
            ? latestChanges.map((c) => `${c.productName} ${FIELD_LABEL[c.field]} ${c.before ?? "없음"} → ${c.after ?? "없음"}`).join(", ")
            : "변경 이력 없음 (버전 1)"}
          {" · "}
          {formatReceivedAt(latest.createdAt)}
        </p>
      </section>
      <section aria-labelledby="versions-title">
        <h2 id="versions-title">버전</h2>
        {versions.map((version) => {
          const prior = order.versions.find((v) => v.version === version.version - 1);
          const changes = prior ? diffVersions(prior.items, version.items) : [];
          const request = requests.find((r) => r.requestId === version.fromRequestId);
          return (
            <article key={version.version} className="panel version">
              <h3>
                버전 {version.version}{" "}
                <span className={version.state === "current" ? "chip chip-status" : "chip"}>
                  {version.state === "current" ? "현재" : "대체됨"}
                </span>
              </h3>
              <p className="muted">
                등록 {formatReceivedAt(version.createdAt)} · 접수 건{" "}
                {request?.exists ? <Link href={`/inbox/${encodeURIComponent(version.fromRequestId)}`}>{version.fromRequestId}</Link> : `${version.fromRequestId} (시험 자료에 없음)`}
              </p>
              <ul className="items">
                {version.items.map((item) => (
                  <li key={item.productName}>
                    <strong>{item.productName}</strong> · {item.quantity} {item.unit} · 단가 {item.unitPrice ?? "없음"}
                  </li>
                ))}
              </ul>
              {changes.length > 0 && (
                <>
                  <p>
                    <strong>이전 버전(버전 {version.version - 1})과 달라진 곳</strong>
                  </p>
                  <ul>
                    {changes.map((c) => (
                      <li key={`${c.productName}-${c.field}`}>
                        {c.productName} · {FIELD_LABEL[c.field]}: <del>{c.before ?? "없음"}</del> → <ins>{c.after ?? "없음"}</ins>
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </article>
          );
        })}
      </section>

      <section aria-labelledby="history-title" className="panel">
        <h2 id="history-title">요청 기록 <span className="muted">(추가만 되고 고칠 수 없습니다)</span></h2>
        {requests.every((r) => r.history.length === 0) ? (
          <p className="muted">연결된 요청 기록이 없습니다.</p>
        ) : (
          requests.map((r) => (
            <div key={r.requestId}>
              <p><strong>접수 건 {r.requestId}</strong></p>
              <ol>
                {r.history.map((e, i) => (
                  <li key={i}>
                    <span className="muted">{formatReceivedAt(e.at)}</span> · {e.from ? `${REQUEST_STATUS_LABEL[e.from]} → ` : ""}
                    <strong>{REQUEST_STATUS_LABEL[e.to]}</strong> · {e.actor} · {e.note}
                  </li>
                ))}
              </ol>
            </div>
          ))
        )}
      </section>
    </div>
  );
}
