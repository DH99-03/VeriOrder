"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DelayedForm } from "../../components/DelayedForm";
import { Icon } from "../../components/Icon";
import { AI_STAGE_LABEL, REQUEST_STATUS_LABEL } from "../../domain/requestLabels";
import { approveRequest } from "../review/actions";
import { MailBodyPreview } from "./MailBodyPreview";
import { productPlaceholder, type ExpandView, type RowView } from "./rows";
import "./inbox.css";

const UNITS = ["kg", "개", "박스"];

// 단순한 건(단위만 빈 건)은 펼친 자리에서 승인까지 끝낸다. 추천 단위는 미리 선택하지 않고 제안으로만 보인다.
function SimpleApprove({ id, expand }: { id: string; expand: ExpandView }) {
  const [unit, setUnit] = useState("");
  const only = expand.lines[0];
  return (
    <DelayedForm action={approveRequest} validate={() => (unit ? null : "단위가 빠졌어요. 단위를 골라 주세요.")}>
      <input type="hidden" name="id" value={id} />
      <input type="hidden" name="l0_productName" value={only.productName} />
      <input type="hidden" name="l0_quantity" value={only.quantity} />
      <input type="hidden" name="l0_unit" value={unit} />
      <input type="hidden" name="l0_unitPrice" value={only.unitPrice} />
      <div className="chips" role="group" aria-label="단위 선택">
        {UNITS.map((u) => (
          <button key={u} type="button" className="chip-button" aria-pressed={unit === u} onClick={() => setUnit(u)}>
            {u}
          </button>
        ))}
        {expand.unitSuggestion && (
          <button type="button" className="chip-button chip-suggest" onClick={() => setUnit(expand.unitSuggestion!.unit)}>
            추천: {expand.unitSuggestion.unit}
          </button>
        )}
      </div>
      <div className="actions" style={{ justifyContent: "flex-start" }}>
        <button type="submit" className="button">
          승인 후 다음
        </button>
        <Link href={`/inbox/${encodeURIComponent(id)}`} className="button-quiet">
          원문 대조 화면 열기
        </Link>
      </div>
    </DelayedForm>
  );
}

function Panel({ row }: { row: RowView }) {
  const e = row.expand;
  if (!e) {
    return (
      <div className="expand-panel">
        <MailBodyPreview body={row.body} read={row.read} hasProduct={row.product !== ""} />
      </div>
    );
  }
  return (
    <div className="expand-panel">
      <div className="box-text">
        <span className="muted">원문</span>
        <p>{e.body}</p>
      </div>
      <p>
        <strong>판단 근거</strong> · {e.why}
      </p>
      <p className="muted">이 데이터로는 알 수 없는 것: {e.unknown}</p>
      {e.simple ? (
        <SimpleApprove id={row.id} expand={e} />
      ) : (
        <Link href={`/inbox/${encodeURIComponent(row.id)}`} className="button">
          자세히 보기
        </Link>
      )}
    </div>
  );
}

const STATUS_ICON = { requested: "inbox", approved: "check", processing: "refresh", done: "check", rejected: "x" } as const;
const TONES = 3; // 거래처 이니셜 동그라미는 인디고 계열 3가지 톤을 이름으로 고정해 번갈아 쓴다(색만으로 구분하지 않고 이름이 함께 보인다)

const tone = (name: string) => [...name].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % TONES;
const shortId = (id: string) => (id.startsWith("sample-") ? id.slice(7) : id.slice(0, 6));

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="ic-field">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

// 넓은 화면의 오른쪽 상세: 고른 접수 건의 원문과 정리 결과(값은 AI가 읽은 것이라 확인 전), 판단 근거와 알 수 없는 것, 승인 흐름.
function Detail({ row }: { row: RowView }) {
  const e = row.expand;
  return (
    <aside className="inbox-detail" aria-label="접수 상세">
      <header className="detail-head">
        <span className={`ic-avatar ic-avatar-${row.customer ? tone(row.customer) : "none"}`} aria-hidden="true">
          {row.customer ? row.customer.slice(0, 1) : "?"}
        </span>
        <div>
          <h2>
            {row.customer ?? "거래처 미식별"} <span className="ic-tag">접수 #{shortId(row.id)}</span>
          </h2>
          <p className="muted small">{row.senderAddress ?? row.customerInfo?.senderAddresses[0] ?? "발신 주소 없음"} · {row.time}</p>
        </div>
        <span className="detail-chips">
          <span className={`st st-${row.status}`}><Icon name={STATUS_ICON[row.status]} />{REQUEST_STATUS_LABEL[row.status]}</span>
          {row.need && <span className="st st-need"><Icon name="alert" />{row.reason ?? "확인 필요"}</span>}
        </span>
      </header>
      {e ? (
        <>
          <div className="detail-boxes">
            <section className="box-text">
              <h3 className="muted">원문</h3>
              <p>{e.body}</p>
            </section>
            <section className="box-text">
              <h3 className="muted">정리 결과</h3>
              <dl className="detail-result">
                <div><dt>품목</dt><dd>{row.product || productPlaceholder(row)}</dd></div>
                <div><dt>수량</dt><dd>{row.quantity || "-"}</dd></div>
                <div><dt>단위</dt><dd>{row.unit ?? (row.product ? <span className="empty-cell">단위 비어 있음</span> : "-")}</dd></div>
              </dl>
            </section>
          </div>
          <p><strong>판단 근거</strong> · {e.why}</p>
          <p className="muted">이 데이터로는 알 수 없는 것: {e.unknown}</p>
          {e.simple ? (
            <SimpleApprove key={row.id} id={row.id} expand={e} />
          ) : (
            <div className="actions" style={{ justifyContent: "flex-start" }}>
              <Link href={`/inbox/${encodeURIComponent(row.id)}`} className="button">자세히 보기</Link>
            </div>
          )}
          {row.need && <p className="muted small">확인 필요가 남아 있어요.</p>}
        </>
      ) : (
        <MailBodyPreview body={row.body} read={row.read} hasProduct={row.product !== ""} />
      )}
    </aside>
  );
}

// 접수 건 한 장: 왼쪽 상태 블록, 가운데 거래처와 연락 정보, 오른쪽 읽은 값(라벨은 작은 회색 글씨 위, 값은 아래).
// 카드 어디를 눌러도 원문이 그 자리에서 펼쳐진다. 값은 AI가 읽은 것이라 확인 전이다.
export function InboxCards({ rows, defaultOpenId, header }: { rows: RowView[]; defaultOpenId?: string; header?: React.ReactNode }) {
  const [openId, setOpenId] = useState<string | null>(rows.some((r) => r.id === defaultOpenId) ? (defaultOpenId ?? null) : null);
  const toggle = (id: string) => setOpenId((cur) => (cur === id ? null : id));
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const selected = rows.find((r) => r.id === (selectedId ?? defaultOpenId)) ?? rows[0];
  // ?open=<id>로 열린 채 시작한 행(앱 화면 시연)이 화면 가운데 오게 한 번 스크롤한다.
  useEffect(() => {
    if (defaultOpenId) document.getElementById(`row-${defaultOpenId}`)?.scrollIntoView({ block: "center" });
  }, [defaultOpenId]);
  return (
    <div className="inbox-split">
    <div className="inbox-list-col">
      {header}
      <ul className="ic-list" aria-label="접수 건">
      {rows.map((row) => {
        const open = openId === row.id;
        const info = row.customerInfo;
        const blockKind = row.need ? "need" : row.status;
        return (
          <li
            key={row.id}
            id={`row-${row.id}`}
            data-row
            tabIndex={0}
            className={row.need ? "ic ic-need" : "ic"}
            aria-current={selected?.id === row.id ? "true" : undefined}
            onClick={(e) => {
              if ((e.target as HTMLElement).closest("a,button,input,select")) return;
              setSelectedId(row.id);
              toggle(row.id);
            }}
            onKeyDown={(e) => {
              if (e.target !== e.currentTarget || e.key !== "Enter") return;
              setSelectedId(row.id);
              toggle(row.id);
            }}
          >
            <div className={`ic-block ic-block-${blockKind}`}>
              <Icon name={row.need ? "alert" : STATUS_ICON[row.status]} />
              <strong>{row.need ? "확인 필요" : REQUEST_STATUS_LABEL[row.status]}</strong>
              <span>{row.need ? (row.reason ?? "") : `AI · ${AI_STAGE_LABEL[row.stage]}`}</span>
            </div>

            <div className="ic-main">
              <h3>
                <span className={`ic-avatar ic-avatar-${row.customer ? tone(row.customer) : "none"}`} aria-hidden="true">
                  {row.customer ? row.customer.slice(0, 1) : "?"}
                </span>
                {row.customer ?? "거래처 미식별"}
                <span className="ic-tag">No.{shortId(row.id)}</span>
                <span className="ic-time">{row.time}</span>
              </h3>
              <p className="ic-subject">{row.subject}</p>
              <ul className="ic-contact" aria-label="거래처 연락 정보">
                {info ? (
                  <>
                    <li><Icon name="mail" />{row.senderAddress ?? info.senderAddresses[0]}</li>
                    <li><Icon name="pin" />{info.deliveryAddress}</li>
                    <li><Icon name="file" />{info.orderFormat} · {info.currency}</li>
                  </>
                ) : row.customer ? (
                  <li><Icon name="mail" />{row.senderAddress ?? "발신 주소 없음"}</li>
                ) : (
                  <li className="ic-warn"><Icon name="mail" />{row.senderAddress ?? "발신 주소 없음"} · 등록되지 않은 발신 주소</li>
                )}
              </ul>
              <button type="button" className="ic-more" aria-expanded={open} onClick={() => toggle(row.id)}>
                원문 {open ? "접기" : "보기"} <Icon name="chevron" />
              </button>
            </div>

            <dl className="ic-fields">
              <Field label="읽은 품목">
                {row.product ? (
                  <>
                    {row.product} · {row.quantity} {row.unit ?? <span className="empty-cell">단위 비어 있음</span>}
                  </>
                ) : (
                  <span className="muted">{productPlaceholder(row)}</span>
                )}
              </Field>
              <Field label="판정">
                {row.judgement ? (
                  <span className={row.judgement.low ? "ai-pill ai-pill-needs_review" : "ai-pill"} title={row.judgement.basis}>
                    {row.judgement.low ? "확신 낮음" : row.judgement.label}
                  </span>
                ) : (
                  "신규"
                )}
              </Field>
              <Field label="단가 확인">{row.priceNote || <span className="muted">-</span>}</Field>
            </dl>

            <div className="ic-side">
              <span className="muted small">
                {row.source} · {row.format}
              </span>
              <span className="small nowrap">{row.time}</span>
              <Link href={`/inbox/${encodeURIComponent(row.id)}`} className="ic-open">
                확인하기 <Icon name="arrow" />
              </Link>
            </div>

            <div className="ic-phone-right">
              <strong>{row.product ? `${row.product} ${row.quantity} ${row.unit ?? "단위 비어 있음"}` : productPlaceholder(row)}</strong>
              <span className={row.need ? "app-status app-status-need" : "app-status"}>
                <Icon name={row.need ? "alert" : STATUS_ICON[row.status]} />
                {row.need && row.reason ? row.reason : REQUEST_STATUS_LABEL[row.status]}
              </span>
            </div>

            {open && (
              <div className="ic-expand">
                <Panel row={row} />
              </div>
            )}
          </li>
        );
      })}
    </ul>
    </div>
    {selected && <Detail row={selected} />}
    </div>
  );
}
