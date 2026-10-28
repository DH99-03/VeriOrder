import Link from "next/link";
import "./inbox.css";
import { formatReceivedAt, needsAttention, type InboxItem } from "../../domain/inbox";
import { StageChip, StatusChip } from "../../components/Chips";

export function InboxList({ items }: { items: InboxItem[] }) {
  if (items.length === 0) {
    return <p className="empty">아직 접수된 메일이 없습니다. 위에서 .eml 파일을 올려 보세요.</p>;
  }
  return (
    <ul className="inbox-list" aria-label="내 접수 건">
      {items.map((item) => (
        <li key={item.id} className={needsAttention(item) ? "inbox-item inbox-attention" : "inbox-item"}>
          <div className="inbox-head">
            <Link href={`/inbox/${encodeURIComponent(item.id)}`} className="inbox-link">
              <strong>{item.subject}</strong>
            </Link>
            {needsAttention(item) && <span className="flag">⚠ 주의 필요</span>}
          </div>
          <p className="inbox-customer">
            {item.customerName ?? "거래처 미식별 (담당자가 고르세요)"}
            <span className="muted"> · {item.sender}</span>
          </p>
          <div className="inbox-chips">
            <StatusChip status={item.status} />
            <StageChip stage={item.stage} />
          </div>
          <p className="muted inbox-meta">
            {item.format} · {item.source === "gmail" ? "Gmail" : "업로드"} · 받은 시각 {formatReceivedAt(item.receivedAt)}
          </p>
        </li>
      ))}
    </ul>
  );
}
