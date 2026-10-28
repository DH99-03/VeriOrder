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
      <form action={rejectMail} className="field reject-mini">
        <input type="hidden" name="id" value={id} />
        <label htmlFor={`reason-${id}`}>반려 사유 (필수)</label>
        <textarea id={`reason-${id}`} name="reason" rows={2} required />
        <button type="submit" className="button-quiet">반려</button>
      </form>
    </div>
  );
}

export function OutboxList({ mails }: { mails: OutboundMail[] }) {
  if (mails.length === 0) return <p className="empty">승인을 기다리는 메일이 없습니다.</p>;
  return (
    <ul className="outbox" aria-label="발송 대기 메일">
      {mails.map((mail) => (
        <li key={mail.id} className="panel">
          <div className="outbox-head">
            <strong>{mail.subject}</strong>
            <span className={mail.status === "pending" ? "chip chip-status" : "chip"}>{OUTBOUND_LABEL[mail.status]}</span>
            <span className="chip chip-ai">{CREATED_BY_LABEL[mail.createdBy]}</span>
          </div>
          <p className="muted">
            받는 사람 {mail.toAddress} · 만든 시각 {formatReceivedAt(mail.createdAt)}
          </p>
          <Link href={`/inbox/${encodeURIComponent(mail.requestId)}`} className="touch-link">
            관련 접수 건 보기
          </Link>
          <pre className="mail-body">{mail.body}</pre>
          {mail.status === "pending" && <Decision id={mail.id} />}
          {mail.status === "sent" && <p className="muted">발송됨 (시험 자료, 실제 메일은 나가지 않았습니다)</p>}
          {mail.status === "rejected" && <p className="muted">반려 사유: {mail.rejectReason}</p>}
        </li>
      ))}
    </ul>
  );
}
