import Link from "next/link";
import { formatReceivedAt } from "../../domain/inbox";
import { CREATED_BY_LABEL, OUTBOUND_LABEL, type OutboundMail } from "../../domain/outbound";
import { approveMail, rejectMail } from "./actions";
import "./approvals.css";

function Decision({ id }: { id: string }) {
  return (
    <div className="decision-row">
      <form action={approveMail}>
        <input type="hidden" name="id" value={id} />
        <button type="submit" className="button">발송 승인</button>
      </form>
      <details className="reject-mini">
        <summary className="button-quiet">반려</summary>
        <form action={rejectMail} className="field">
          <input type="hidden" name="id" value={id} />
          <label htmlFor={`reason-${id}`}>반려 사유 (필수)</label>
          <textarea id={`reason-${id}`} name="reason" rows={2} required />
          <button type="submit" className="button-quiet">반려하기</button>
        </form>
      </details>
    </div>
  );
}

// 승인 대기 메일을 위에, 처리가 끝난 메일(발송·반려)은 아래 "처리 끝난 메일"로 나눠 보인다.
export function OutboxList({ mails }: { mails: OutboundMail[] }) {
  if (mails.length === 0) return <p className="empty">승인을 기다리는 메일이 없습니다.</p>;
  const pending = mails.filter((m) => m.status === "pending");
  const done = mails.filter((m) => m.status !== "pending");
  return (
    <>
      {pending.length === 0 ? <p className="empty">승인을 기다리는 메일이 없습니다.</p> : <MailItems mails={pending} label="발송 대기 메일" />}
      {done.length > 0 && (
        <>
          <h2>처리 끝난 메일</h2>
          <MailItems mails={done} label="처리 끝난 메일" folded />
        </>
      )}
    </>
  );
}

function MailHead({ mail }: { mail: OutboundMail }) {
  return (
    <>
      <div className="outbox-head">
        <strong>{mail.subject}</strong>
        <span className={mail.status === "pending" ? "chip chip-status" : "chip"}>{OUTBOUND_LABEL[mail.status]}</span>
        <span className="chip">{CREATED_BY_LABEL[mail.createdBy]}</span>
      </div>
      <p className="muted">
        받는 사람 {mail.toAddress} · 만든 시각 {formatReceivedAt(mail.createdAt)}
      </p>
    </>
  );
}

function MailBody({ mail }: { mail: OutboundMail }) {
  return (
    <>
      <Link href={`/approvals?ref=${encodeURIComponent(mail.requestId)}`} scroll={false} className="touch-link">
        관련 접수 건 보기
      </Link>
      <pre className="mail-body">{mail.body}</pre>
      {mail.status === "pending" && <Decision id={mail.id} />}
      {mail.status === "sent" && <p className="muted">발송됨 (시험 자료, 실제 메일은 나가지 않았습니다)</p>}
      {mail.status === "rejected" && <p className="muted">반려 사유: {mail.rejectReason}</p>}
    </>
  );
}

// 처리가 끝난 메일은 제목 줄만 보이고, 누르면 본문이 펼쳐진다(공간을 덜 차지하게).
function MailItems({ mails, label, folded = false }: { mails: OutboundMail[]; label: string; folded?: boolean }) {
  return (
    <ul className="outbox" aria-label={label}>
      {mails.map((mail) =>
        folded ? (
          <li key={mail.id} className="panel panel-fold">
            <details className="mail-fold">
              <summary>
                <strong>{mail.subject}</strong>
                <span className="chip">{OUTBOUND_LABEL[mail.status]}</span>
                <span className="chip">{CREATED_BY_LABEL[mail.createdBy]}</span>
                <span className="muted small fold-meta">
                  {mail.toAddress} · {formatReceivedAt(mail.createdAt)}
                </span>
              </summary>
              <MailBody mail={mail} />
            </details>
          </li>
        ) : (
          <li key={mail.id} className="panel">
            <MailHead mail={mail} />
            <MailBody mail={mail} />
          </li>
        ),
      )}
    </ul>
  );
}
