import Link from "next/link";
import { StageChip, StatusChip } from "../../components/Chips";
import type { RowView } from "../inbox/rows";
import { PanelEsc } from "./PanelEsc";

// 승인 대기함 옆에 뜨는 "관련 접수 건" 창. 메일을 승인·반려하는 동안 근거를 훑어보는 용도라 읽기 전용이다.
export function RelatedPanel({ requestId, row }: { requestId: string; row: RowView | null }) {
  const e = row?.expand;
  return (
    <aside className="ref-panel" aria-label="관련 접수 건">
      <PanelEsc />
      <div className="ref-head">
        <strong>관련 접수 건</strong>
        <Link href="/approvals" scroll={false} className="button-quiet">
          닫기 <kbd>Esc</kbd>
        </Link>
      </div>
      {!row ? (
        <p className="muted">접수 건 {requestId}을(를) 찾을 수 없어요(시험 자료에 없음).</p>
      ) : (
        <>
          <h2>{row.subject}</h2>
          <p className="muted small">
            {row.customer ?? "거래처 미식별"} · {row.source} · {row.format} · {row.time}
          </p>
          <p className="ref-chips">
            <StatusChip status={row.status} />
            <StageChip stage={row.stage} />
            {row.reason && <span className="small">({row.reason})</span>}
          </p>
          {e ? (
            <>
              <h3>메일 원문</h3>
              <div className="ref-body">{e.body}</div>
              <h3>AI가 읽은 값 <span className="muted small">(추출값, 확인 전)</span></h3>
              <ul className="ref-lines">
                {e.lines.map((l, i) => (
                  <li key={i}>
                    {l.productName || "품목 없음"} · {l.quantity || "수량 없음"} · {l.unit || <span className="empty-cell">단위 비어 있음</span>}
                  </li>
                ))}
              </ul>
              <p className="small"><strong>판단 근거</strong> · {e.why}</p>
              <p className="small muted">이 데이터로는 알 수 없는 것: {e.unknown}</p>
            </>
          ) : (
            <p className="muted">이 건은 원문 대조 자료가 아직 없어요.</p>
          )}
          <Link href={`/inbox/${encodeURIComponent(requestId)}`} className="button-quiet">
            전체 화면으로 열기
          </Link>
        </>
      )}
    </aside>
  );
}
