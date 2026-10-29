import Link from "next/link";
import { Icon } from "../../components/Icon";
import { REQUEST_STATUS_LABEL } from "../../domain/requestLabels";
import { productPlaceholder, type RowView } from "../inbox/rows";

const STATUS_ICON = { requested: "inbox", approved: "check", processing: "refresh", done: "check", rejected: "x" } as const;

// 홈의 "최근 접수" 한 줄 목록(참고 화면의 최근 거래): 거래처(굵게) · 제목 / 오른쪽 품목·수량·단위와 상태(아이콘+글자).
// 확인 필요 건은 상태 자리에 "⚠ 이유"가 빨강으로 보인다. 누르면 확인 화면으로 간다.
export function RecentList({ rows }: { rows: RowView[] }) {
  if (rows.length === 0) return <p className="muted app-empty-note">조건에 맞는 접수 건이 없어요.</p>;
  return (
    <ul className="app-rows" aria-label="최근 접수">
      {rows.map((row) => (
        <li key={row.id}>
          <Link href={`/inbox/${encodeURIComponent(row.id)}`} className={row.need ? "app-row app-row-need" : "app-row"}>
            <span className="app-row-main">
              <strong>{row.customer ?? "거래처 미식별"}</strong>
              <span className="muted small">
                {row.time} · No.{row.id.startsWith("sample-") ? row.id.slice(7) : row.id.slice(0, 6)}
              </span>
            </span>
            <span className="app-row-side">
              <strong>{row.product ? `${row.product} ${row.quantity} ${row.unit ?? ""}`.trim() : productPlaceholder(row)}</strong>
              <span className={row.need ? "app-status app-status-need" : "app-status"}>
                <Icon name={row.need ? "alert" : STATUS_ICON[row.status]} />
                {row.need && row.reason ? row.reason : REQUEST_STATUS_LABEL[row.status]}
              </span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
