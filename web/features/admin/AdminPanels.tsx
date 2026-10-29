import { Icon } from "../../components/Icon";
import { ROLES, ROLE_LABEL } from "../../domain/access";
import { formatReceivedAt } from "../../domain/inbox";
import type { Member } from "../../domain/members";
import { REQUEST_STATUS_LABEL, type RequestStatus } from "../../domain/requestLabels";
import type { HistoryEvent } from "../../data/mockReview";
import { changeMemberRole } from "./actions";
import "./admin.css";

export function Stats({ byStatus, total, mail, today, mismatch = false, testData }: { byStatus: Record<string, number>; total: number; mail?: { pending: number; sent: number }; today?: number; mismatch?: boolean; testData: boolean }) {
  const statusSum = (Object.keys(REQUEST_STATUS_LABEL) as RequestStatus[]).reduce((sum, status) => sum + (byStatus[status] ?? 0), 0);
  return (
    <section aria-labelledby="stats-title" className="panel">
      <h2 id="stats-title">집계 (전체 접수 {total}건 기준)</h2>
      <dl className="stats">
        {(Object.keys(REQUEST_STATUS_LABEL) as RequestStatus[]).map((status) => (
          <div key={status}>
            <dt>{REQUEST_STATUS_LABEL[status]}</dt>
            <dd>{byStatus[status] ?? 0}건</dd>
          </div>
        ))}
        {today !== undefined && (
          <div>
            <dt>오늘 접수</dt>
            <dd>{today}건</dd>
          </div>
        )}
        {mail && (
          <>
            <div>
              <dt>메일 승인 대기</dt>
              <dd>{mail.pending}건</dd>
            </div>
            <div>
              <dt>메일 발송</dt>
              <dd>{mail.sent}건</dd>
            </div>
          </>
        )}
      </dl>
      {!mismatch && statusSum === total && <p className="chip st st-approved"><Icon name="check" />상태별 합 {statusSum}건이 전체 접수와 같아요</p>}
      {mismatch && <p role="alert" className="notice notice-error">상태별 숫자의 합이 전체 접수 건과 달라요. 관리자(서비스 개발자)에게 알려 주세요.</p>}
      <p className="muted">분모는 전체 접수 건이며 상태별 합이 같아야 합니다. 손으로 센 값과 맞는지 확인하세요.{testData && " (시험 자료)"}</p>
    </section>
  );
}

export function MemberList({ members, masked = false }: { members: Member[]; masked?: boolean }) {
  return (
    <section aria-labelledby="members-title">
      <h2 id="members-title">회원과 역할</h2>
      <p className="muted">
        {masked && "이메일과 이름은 일부만 보여요. "}본인 계정의 역할을 관리자가 아닌 것으로 바꾸면 이 화면을 더 열 수 없어요(관리자가 한 명뿐이면 바꿀 수 없어요).
      </p>
      {members.length === 0 && <p className="muted">아직 회원이 없어요.</p>}
      <ul className="members">
        {members.map((member) => (
          <li key={member.id} className="panel">
            <strong>{member.name}</strong> <span className="muted">{member.email} · 가입 {formatReceivedAt(member.joinedAt)}</span>
            <form action={changeMemberRole} className="role-form">
              <input type="hidden" name="id" value={member.id} />
              <div className="field">
                <label htmlFor={`role-${member.id}`}>역할</label>
                <select id={`role-${member.id}`} name="role" defaultValue={member.role}>
                  {ROLES.map((role) => (
                    <option key={role} value={role}>
                      {ROLE_LABEL[role]}
                    </option>
                  ))}
                </select>
              </div>
              <button type="submit" className="button-quiet">역할 변경</button>
            </form>
          </li>
        ))}
      </ul>
    </section>
  );
}

// 접수 건의 제목·보낸 사람 같은 메일 내용은 보이지 않는다. 관리자의 열람 범위가 정해지기 전이다(ERD-rules 9-2).
export function HistoryLog({ events }: { events: (HistoryEvent & { requestId: string })[] }) {
  return (
    <section aria-labelledby="log-title" className="panel">
      <h2 id="log-title">요청 기록 <span className="muted">(상태 변화만, 메일 내용은 보이지 않습니다)</span></h2>
      {events.length === 0 && <p className="muted">아직 요청 기록이 없어요.</p>}
      <ol className="log">
        {events.map((e, i) => (
          <li key={i}>
            <span className="muted">{formatReceivedAt(e.at)}</span> · 요청 {e.requestId} ·{" "}
            {e.from ? `${REQUEST_STATUS_LABEL[e.from]} → ` : ""}
            <strong>{REQUEST_STATUS_LABEL[e.to]}</strong> · {e.actor}
          </li>
        ))}
      </ol>
    </section>
  );
}
