import { AGREEMENT_KINDS } from "../../domain/agreement";
import { formatReceivedAt } from "../../domain/inbox";
import type { SavedAgreement } from "../../domain/agreement";
import { evidenceText, replacedBy, valueText } from "../../domain/agreementLine";

// 이 접수 건에서 저장한 합의. 값이 바뀌면 이전 줄은 지우지 않고 "대체됨"으로 남는다(PRD D16). 내가 저장한 것만 보인다(Q-17은 팀 결정 대기).
export function SavedAgreements({ agreements, testData }: { agreements: SavedAgreement[]; testData: boolean }) {
  if (agreements.length === 0) return null;
  return (
    <section className="history" aria-label="저장한 합의">
      <h2>저장한 합의 <span className="muted small">({testData && "시험 자료 · "}내가 저장한 것만 보여요)</span></h2>
      <ul className="agreement-list">
        {[...agreements].reverse().map((a) => {
          const value = valueText(a.input);
          const evidence = evidenceText(a.input.evidence);
          const next = a.state === "current" ? null : replacedBy(agreements, a);
          return (
            <li key={a.id} className={a.state === "current" ? undefined : "agreement-old"}>
              <span className={a.state === "current" ? "chip chip-status" : "chip"}>{a.state === "current" ? "현재" : "대체됨"}</span>{" "}
              {a.customerName && `${a.customerName} · `}
              <strong>{AGREEMENT_KINDS[a.input.kind as keyof typeof AGREEMENT_KINDS]}</strong>
              {a.input.productName && ` · ${a.input.productName}`}
              {value && <> · <strong>{value}</strong></>}
              <div className="muted small">
                {a.input.summary}
                {a.input.effectiveFrom && ` · 적용 ${a.input.effectiveFrom}`} · 저장 {formatReceivedAt(a.createdAt)}
                {evidence && ` · 근거: ${evidence}`}
                {next && ` · ${formatReceivedAt(next.createdAt)} 새 값으로 대체됨`}
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
