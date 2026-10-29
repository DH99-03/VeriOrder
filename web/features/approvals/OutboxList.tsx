import Link from "next/link";
import { Icon } from "../../components/Icon";
import { formatReceivedAt } from "../../domain/inbox";
import { CREATED_BY_LABEL, OUTBOUND_LABEL, type OutboundMail, type OutboundStatus } from "../../domain/outbound";
import { approveMail, rejectMail } from "./actions";
import "./approvals.css";

const BLOCK_ICON = { pending: "send", approved: "check", sent: "check", failed: "x", rejected: "x" } as const;
const BLOCK_CLASS: Record<OutboundStatus, string> = { pending: "requested", approved: "approved", sent: "done", failed: "rejected", rejected: "rejected" };
const TONES = 3;
const tone = (name: string) => [...name].reduce((sum, ch) => sum + ch.charCodeAt(0), 0) % TONES;
const shortId = (id: string) => (id.startsWith("sample-") ? id.slice(7) : id.slice(0, 6));

// 보내기 전 메일은 제목·본문을 마지막으로 다듬을 수 있다. 보내기를 누르면 고친 글이 그대로 남는다.
function Decision({ id, subject, body }: { id: string; subject: string; body: string }) {
  return (
    <div className="decision-row">
      <form id={`send-${id}`} action={approveMail} className="mail-edit">
        <input type="hidden" name="id" value={id} />
        <div className="field">
          <label htmlFor={`subject-${id}`}>제목</label>
          <input id={`subject-${id}`} name="subject" defaultValue={subject} required maxLength={200} />
        </div>
        <div className="field">
          <label htmlFor={`body-${id}`}>본문</label>
          <textarea id={`body-${id}`} name="body" rows={8} defaultValue={body} required maxLength={5000} />
        </div>
      </form>
      {/* 두 버튼은 한 줄에 둔다. 보내기는 위 양식(form 속성)을 보내고, 보내지 않기는 눌러야 사유 칸이 아래로 펼쳐진다 */}
      <div className="mail-actions">
        <button type="submit" form={`send-${id}`} className="button">보내기</button>
        <details className="reject-mini">
          <summary className="button-quiet">보내지 않기</summary>
          <form action={rejectMail} className="field reject-form">
            <input type="hidden" name="id" value={id} />
            <label htmlFor={`reason-${id}`}>보내지 않는 사유 (필수)</label>
            <textarea id={`reason-${id}`} name="reason" rows={2} required />
            <button type="submit" className="button-quiet">보내지 않기 확정</button>
          </form>
        </details>
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="ic-field">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

// 메일 한 장: 접수함 카드와 같은 모양(왼쪽 상태 블록, 가운데 거래처·받는 사람, 오른쪽 값 칸).
// 승인 대기 메일은 읽지 않고 발송하지 않도록 본문과 승인·반려 버튼을 항상 펼쳐 둔다. 처리가 끝난 메일은 눌러야 본문이 나온다.
function MailCard({ mail, customer, selected, linkToInbox }: { mail: OutboundMail; customer: string | null; selected: boolean; linkToInbox: boolean }) {
  const pending = mail.status === "pending";
  const note = mail.status === "rejected" || mail.status === "failed" ? (mail.rejectReason ?? "") : mail.status === "sent" ? "보냄" : pending ? "보내기 전 · 발송 안 됨" : "발송 준비";
  return (
    <li className={pending ? "ic ic-need" : "ic"} aria-current={selected ? "true" : undefined}>
      <div className={`ic-block ic-block-${BLOCK_CLASS[mail.status]}`}>
        <Icon name={BLOCK_ICON[mail.status]} />
        <strong>{OUTBOUND_LABEL[mail.status]}</strong>
        <span>{CREATED_BY_LABEL[mail.createdBy]}</span>
      </div>

      <div className="ic-main">
        <h3>
          <span className={`ic-avatar ic-avatar-${customer ? tone(customer) : "none"}`} aria-hidden="true">
            {customer ? customer.slice(0, 1) : "?"}
          </span>
          {customer ?? "거래처 미식별"}
          <span className="ic-tag">접수 No.{shortId(mail.requestId)}</span>
        </h3>
        <p className="ic-subject">{mail.subject}</p>
        <ul className="ic-contact" aria-label="받는 사람">
          <li><Icon name="mail" />{mail.toAddress}</li>
          <li><Icon name="file" />만든 시각 {formatReceivedAt(mail.createdAt)}</li>
        </ul>
      </div>

      <dl className="ic-fields">
        <Field label="작성">{CREATED_BY_LABEL[mail.createdBy]}</Field>
        <Field label="상태">{OUTBOUND_LABEL[mail.status]}</Field>
        <Field label={mail.status === "rejected" || mail.status === "failed" ? "사유" : "발송"}>{note}</Field>
      </dl>

      <div className="ic-side">
        <Link href={linkToInbox ? `/inbox/${encodeURIComponent(mail.requestId)}` : `/approvals?ref=${encodeURIComponent(mail.requestId)}`} scroll={linkToInbox} className="ic-open">
          관련 접수 건 보기 <Icon name="arrow" />
        </Link>
      </div>

      <div className="ic-phone-right">
        <strong>{OUTBOUND_LABEL[mail.status]}</strong>
        <span className={pending ? "app-status app-status-need" : "app-status"}>
          <Icon name={BLOCK_ICON[mail.status]} />
          {CREATED_BY_LABEL[mail.createdBy]}
        </span>
      </div>

      {pending && (
        <div className="ic-expand">
          <Decision id={mail.id} subject={mail.subject} body={mail.body} />
        </div>
      )}
      {/* 보내기에 실패한 메일은 이유가 위 "사유"에 보이고, 고친 뒤 같은 버튼으로 다시 보낸다(제목·본문은 다시 쓰지 않는다) */}
      {mail.status === "failed" && (
        <div className="ic-expand">
          <form action={approveMail} className="mail-actions">
            <input type="hidden" name="id" value={mail.id} />
            <button type="submit" className="button">다시 보내기</button>
          </form>
        </div>
      )}
      {/* 처리가 끝난 메일의 본문은 카드 전체 폭에서 펼쳐 읽는다(좁은 가운데 칸에 가두지 않는다) */}
      {!pending && (
        <details className="mail-fold ic-expand">
          <summary className="button-quiet">
            메일 본문 보기 <Icon name="chevron" />
          </summary>
          <pre className="mail-body">{mail.body}</pre>
        </details>
      )}
    </li>
  );
}

// 승인 대기 메일을 위에, 처리가 끝난 메일은 아래에 나눠 보인다.
// linkToInbox: 실제 DB에서는 옆 창 대신 접수 건 확인 화면으로 바로 간다.
export function OutboxList({ mails, customers, selectedRequestId, linkToInbox = false }: { mails: OutboundMail[]; customers: Record<string, string | null>; selectedRequestId?: string | null; linkToInbox?: boolean }) {
  if (mails.length === 0) return <p className="empty">조건에 맞는 메일이 없습니다.</p>;
  const pending = mails.filter((m) => m.status === "pending");
  const done = mails.filter((m) => m.status !== "pending");
  const card = (m: OutboundMail) => <MailCard key={m.id} mail={m} customer={customers[m.requestId] ?? null} selected={m.requestId === selectedRequestId} linkToInbox={linkToInbox} />;
  return (
    <>
      {pending.length > 0 && <ul className="ic-list" aria-label="보내기 전 메일">{pending.map(card)}</ul>}
      {done.length > 0 && (
        <>
          <h2 className="list-title">처리 끝난 메일</h2>
          <ul className="ic-list" aria-label="처리 끝난 메일">{done.map(card)}</ul>
        </>
      )}
    </>
  );
}

const CHIP_CLASS: Record<OutboundStatus, string> = { pending: "st-need", approved: "st-approved", sent: "st-done", failed: "st-rejected", rejected: "st-rejected" };

function StatusChip({ status }: { status: OutboundStatus }) {
  return (
    <span className={`st ${CHIP_CLASS[status]}`}>
      <Icon name={status === "pending" ? "alert" : BLOCK_ICON[status]} />
      {OUTBOUND_LABEL[status]}
    </span>
  );
}

// 메일함형 목록: 한 줄 행을 누르면 오른쪽 상세에 그 메일이 열린다(?m=). 보내기 전 메일을 위에, 처리가 끝난 메일은 아래에 둔다.
export function MailList({ mails, customers, selectedId, base, header }: { mails: OutboundMail[]; customers: Record<string, string | null>; selectedId?: string; base: string; header?: React.ReactNode }) {
  // 0건이어도 걸러 보기 탭은 그대로 보인다.
  if (mails.length === 0) {
    return (
      <div className="mail-list-col">
        {header}
        <p className="empty">조건에 맞는 메일이 없습니다.</p>
      </div>
    );
  }
  return (
    <div className="mail-list-col">
      {header}
      <ul className="mail-list" aria-label="보낼 메일">
      {mails.map((mail) => (
        <li key={mail.id} className="mail-row" aria-current={mail.id === selectedId ? "true" : undefined}>
          <Link href={`/approvals?${base}${base ? "&" : ""}m=${encodeURIComponent(mail.id)}`} scroll={false} className="mail-row-link">
            <span className="mail-row-top">
              <strong>{customers[mail.requestId] ?? "거래처 미식별"}</strong>
              <span className="muted">{formatReceivedAt(mail.createdAt)}</span>
            </span>
            <span className="muted">{mail.subject}</span>
            <StatusChip status={mail.status} />
          </Link>
        </li>
      ))}
    </ul>
    </div>
  );
}

// 오른쪽 상세: 보내기 전 메일은 받는 사람·제목·본문이 항상 펼쳐져 있어 읽고 나서만 보낼 수 있다. 처리가 끝난 메일은 본문을 읽기만 한다.
export function MailDetail({ mail, customer, linkToInbox }: { mail: OutboundMail; customer: string | null; linkToInbox: boolean }) {
  const pending = mail.status === "pending";
  return (
    <aside className="mail-detail" aria-label="메일 상세">
      <header className="mail-detail-head">
        <span className={`ic-avatar ic-avatar-${customer ? tone(customer) : "none"}`} aria-hidden="true">{customer ? customer.slice(0, 1) : "?"}</span>
        <div>
          <h2>{customer ?? "거래처 미식별"} <span className="ic-tag">접수 #{shortId(mail.requestId)}</span></h2>
          <p className="muted small">{CREATED_BY_LABEL[mail.createdBy]} · 만든 시각 {formatReceivedAt(mail.createdAt)}</p>
        </div>
        <StatusChip status={mail.status} />
      </header>
      <section className="box-text mail-box" aria-label="거래처로 나갈 메일">
        <h3 className="muted">거래처로 나갈 메일</h3>
        <dl className="mail-meta">
          <div><dt>받는 사람</dt><dd>{mail.toAddress}</dd></div>
          {!pending && <div><dt>제목</dt><dd>{mail.subject}</dd></div>}
        </dl>
        {pending ? <Decision id={mail.id} subject={mail.subject} body={mail.body} /> : <pre className="mail-body">{mail.body}</pre>}
      </section>
      {mail.status === "rejected" && mail.rejectReason && <p className="muted">보내지 않는 사유: {mail.rejectReason}</p>}
      <p>
        <Link href={linkToInbox ? `/inbox/${encodeURIComponent(mail.requestId)}` : `/approvals?ref=${encodeURIComponent(mail.requestId)}`} scroll={linkToInbox}>
          관련 접수 건 보기
        </Link>
      </p>
    </aside>
  );
}
