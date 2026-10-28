import Link from "next/link";
import { notFound } from "next/navigation";
import { StageChip, StatusChip } from "@/web/components/Chips";
import { getInboxItems } from "@/web/data/mockInbox";
import { getHistory, getReview } from "@/web/data/mockReview";
import { formatReceivedAt } from "@/web/domain/inbox";
import { REQUEST_STATUS_LABEL } from "@/web/domain/requestLabels";
import { requireAccess } from "@/web/features/auth/guard";
import { approveRequest } from "@/web/features/review/actions";
import { HistoryList, RejectForm, RevisionCompare, VerdictBanner } from "@/web/features/review/Parts";
import { ReviewBoard } from "@/web/features/review/ReviewBoard";
import "@/web/features/inbox/inbox.css"; // 칩·알림·색 변수를 접수함과 같이 쓴다
import "@/web/features/review/review.css";

export const metadata = { title: "원문 대조 확인" };

const NOTICES: Record<string, { text: string; urgent: boolean }> = {
  approved: { text: "승인했습니다. 주문 번호가 만들어져 완료되었습니다 (시험 자료, 실제 등록 아님).", urgent: false },
  rejected: { text: "반려했습니다. 사유는 처리 기록에 남았습니다.", urgent: false },
  blocked: { text: "비어 있는 필수 값이 있어 승인하지 못했습니다. 아래 안내를 확인하세요.", urgent: true },
  reason: { text: "반려 사유를 입력해야 반려할 수 있습니다.", urgent: true },
  closed: { text: "이미 처리된 건이라 다시 열 수 없습니다. 고칠 내용은 새로 신청하세요.", urgent: true },
};

export default async function Page({ params, searchParams }: PageProps<"/inbox/[id]">) {
  await requireAccess("/inbox");
  const { id } = await params;
  const { result } = await searchParams;
  const item = getInboxItems().find((i) => i.id === id);
  if (!item) notFound();
  const detail = getReview(id);
  const notice = typeof result === "string" ? NOTICES[result] : undefined;
  const canDecide = item.status === "requested";

  return (
    <section>
      <p>
        <Link href="/inbox" className="back-link">← 접수함으로</Link>
      </p>
      <h1>{item.subject}</h1>
      <p className="muted">
        {item.customerName ?? "거래처 미식별"} · {item.sender} · 받은 시각 {formatReceivedAt(item.receivedAt)} (시험 자료)
      </p>
      <p className="inbox-chips">
        <StatusChip status={item.status} />
        <StageChip stage={item.stage} />
      </p>
      {notice && (
        <p role={notice.urgent ? "alert" : "status"} className={notice.urgent ? "notice notice-error" : "notice"}>
          {notice.text}
        </p>
      )}
      {!canDecide && (
        <p className="muted">
          이 건은 이미 &ldquo;{REQUEST_STATUS_LABEL[item.status]}&rdquo; 상태입니다. 반려·완료된 건은 다시 열지 않습니다.
        </p>
      )}
      {detail ? (
        <>
          <VerdictBanner verdict={detail.verdict} />
          <RevisionCompare detail={detail} />
          <ReviewBoard detail={detail} canDecide={canDecide} approveAction={approveRequest} />
          {canDecide && <RejectForm id={id} />}
        </>
      ) : (
        <p className="empty">
          이 건은 원문 대조 자료가 아직 없습니다. 메일에서 값을 읽는 기능을 연결하면 여기에 원문과 추출값이 나란히 보입니다.
        </p>
      )}
      <HistoryList events={getHistory(id)} />
    </section>
  );
}
