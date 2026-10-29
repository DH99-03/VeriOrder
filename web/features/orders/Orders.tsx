import Link from "next/link";
import { Icon } from "../../components/Icon";
import { formatReceivedAt, } from "../../domain/inbox";
import { currentVersion, diffVersions, type Order } from "../../domain/orders";
import { FIELD_LABEL } from "../../domain/review";
import type { HistoryEvent } from "../../data/mockReview";
import { REQUEST_STATUS_LABEL } from "../../domain/requestLabels";
import "./orders.css";

const TONES = 3;
const tone = (name: string) => [...name].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % TONES;
const shortId = (id: string) => (id.startsWith("sample-") ? id.slice(7) : id.slice(0, 6));

export type OrderCustomer = { deliveryAddress: string; orderFormat: string; currency: string };

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="ic-field">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

// 접수함 카드와 같은 모양. 왼쪽 블록은 버전(수정이 반영되면 진한 색), 가운데는 거래처와 연락 정보, 오른쪽은 현재 값.
// 카드 어디를 눌러도 옆 창에 상세가 뜬다("상세 보기" 링크가 카드 전체를 덮는다).
export function OrderList({ orders, customers, selectedId, query, header, emptyText }: { orders: Order[]; customers: Record<string, OrderCustomer | undefined>; selectedId?: string; query?: string; header?: React.ReactNode; emptyText?: string }) {
  // 0건이어도 걸러 보기 탭은 그대로 보여서 다른 탭으로 돌아갈 수 있다.
  if (orders.length === 0) {
    return (
      <>
        {header}
        <p className="empty">{emptyText ?? "아직 등록된 주문이 없습니다. 접수함에서 확인·승인하면 여기에 생깁니다."}</p>
      </>
    );
  }
  return (
    <>
    {header}
    <ul className="ic-list" aria-label="내 주문">
      {orders.map((order) => {
        const current = currentVersion(order);
        const first = current?.items[0];
        const more = (current?.items.length ?? 0) - 1;
        const revised = order.versions.length > 1;
        const info = customers[order.customerName];
        return (
          <li key={order.id} className="ic ic-link" aria-current={order.id === selectedId ? "true" : undefined}>
            <div className={`ic-block ${revised ? "ic-block-done" : "ic-block-requested"}`}>
              <Icon name="box" />
              <strong>버전 {current?.version}</strong>
              <span>{revised ? "수정 반영" : "신규 등록"}</span>
            </div>

            <div className="ic-main">
              <h3>
                <span className={`ic-avatar ic-avatar-${tone(order.customerName)}`} aria-hidden="true">
                  {order.customerName.slice(0, 1)}
                </span>
                {order.customerName}
                <span className="ic-tag">{order.orderNo}</span>
              </h3>
              <p className="ic-subject">발주번호 {order.poNumber ?? "없음"}</p>
              <ul className="ic-contact" aria-label="거래처 정보">
                {info && (
                  <>
                    <li><Icon name="pin" />{info.deliveryAddress}</li>
                    <li><Icon name="file" />{info.orderFormat} · {info.currency}</li>
                  </>
                )}
                <li><Icon name="mail" />근거 접수 No.{shortId(current?.fromRequestId ?? "")}</li>
              </ul>
            </div>

            <dl className="ic-fields">
              <Field label="품목">
                {first?.productName ?? <span className="muted">-</span>}
                {more > 0 && <span className="muted"> 외 {more}건</span>}
              </Field>
              <Field label="수량·단위">{first ? `${first.quantity} ${first.unit}` : "-"}</Field>
              <Field label="전체 버전">{order.versions.length}개</Field>
            </dl>

            <div className="ic-side">
              <span className="small nowrap">{current ? formatReceivedAt(current.createdAt) : "-"}</span>
              <Link href={`/orders?${new URLSearchParams({ ...(query ? { q: query } : {}), o: order.id })}`} scroll={false} className="ic-open">
                상세 보기 <Icon name="arrow" />
              </Link>
            </div>

            <div className="ic-phone-right">
              <strong>{first ? `${first.productName}${more > 0 ? ` 외 ${more}건` : ""} ${first.quantity}${first.unit}` : "-"}</strong>
              <span className="app-status">
                <Icon name={revised ? "refresh" : "box"} />
                버전 {current?.version}
              </span>
            </div>
          </li>
        );
      })}
    </ul>
    </>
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
