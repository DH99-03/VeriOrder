import Link from "next/link";
import { notFound } from "next/navigation";
import { Notice } from "@/web/components/Notice";
import { StageChip, StatusChip } from "@/web/components/Chips";
import { Toast } from "@/web/components/Toast";
import { getInboxItems } from "@/web/data/mockInbox";
import { getOrders } from "@/web/data/mockOrders";
import { getHistory, getReview } from "@/web/data/mockReview";
import { formatReceivedAt, needsAttention, sortInbox } from "@/web/domain/inbox";
import { REQUEST_STATUS_LABEL } from "@/web/domain/requestLabels";
import { requireAccess } from "@/web/features/auth/guard";
import { HistoryList, VerdictBanner } from "@/web/features/review/Parts";
import { SavedAgreements } from "@/web/features/review/SavedAgreements";
import { getAgreements } from "@/web/data/mockAgreements";
import { ReviewBoard } from "@/web/features/review/ReviewBoard";

export const metadata = { title: "원문 대조 확인" };

const NOTICES: Record<string, { text: string; urgent: boolean }> = {
  blocked: { text: "비어 있는 필수 값이 있어 승인하지 못했어요. 값을 채우고 다시 눌러 주세요.", urgent: true },
  reason: { text: "반려 사유를 입력해야 반려할 수 있어요.", urgent: true },
  closed: { text: "이미 처리된 건이라 다시 열 수 없어요. 고칠 내용은 새로 신청하세요.", urgent: true },
  "draft-invalid": { text: "제목과 본문을 입력해 주세요.", urgent: true },
  "mail-sent": { text: "질문 메일을 승인했어요 (시험 자료, 실제 메일은 나가지 않았어요).", urgent: false },
  "mail-saved": { text: "질문 메일 초안을 승인 대기함에 남겼어요. 승인 전에는 발송되지 않아요.", urgent: false },
};

const text = (value: string | string[] | undefined) => (typeof value === "string" ? value : "");

export default async function Page({ params, searchParams }: PageProps<"/inbox/[id]">) {
  await requireAccess("/inbox");
  const { id } = await params;
  const sp = await searchParams;
  const items = getInboxItems();
  const item = items.find((i) => i.id === id);
  if (!item) notFound();
  const detail = getReview(id);
  const result = text(sp.result);
  const notice = NOTICES[result];
  const orderNo = text(sp.order);
  const order = orderNo ? getOrders().find((o) => o.orderNo === orderNo) : undefined;
  const canDecide = item.status === "requested";

  const queue = sortInbox(items).filter((i) => needsAttention(i) && i.status === "requested");
  const position = queue.findIndex((i) => i.id === id);
  const progress = position >= 0 ? { index: position + 1, total: queue.length } : null;
  const previousText =
    detail?.verdict.kind === "revision"
      ? detail.verdict.before.map((b) => `${b.productName} ${b.quantity}${b.unit}${b.unitPrice ? `, 단가 ${b.unitPrice}원` : ""}`).join(" / ")
      : "";

  return (
    <section>
      {result === "approved" && (
        <Toast text={`${orderNo || "주문"} 등록됐어요`} href={order ? `/orders/${encodeURIComponent(order.id)}` : "/orders"} linkLabel="보기" />
      )}
      {result === "rejected" && <Notice text="반려했어요. 사유는 처리 기록에 남았어요." />}
      {notice && <Notice {...notice} />}
      <h1>{item.subject}</h1>
      <p className="muted">
        {item.customerName ?? "거래처 미식별"} · {item.sender} · 받은 시각 {formatReceivedAt(item.receivedAt)} (시험 자료)
      </p>
      <p>
        <StatusChip status={item.status} /> <StageChip stage={item.stage} />
        {item.reason && <span className="muted"> ({item.reason})</span>}
      </p>
      {!canDecide && (
        <p className="muted">
          이 건은 이미 &ldquo;{REQUEST_STATUS_LABEL[item.status]}&rdquo; 상태예요. 반려·완료된 건은 열람만 할 수 있어요.{" "}
          <Link href="/inbox">목록으로</Link>
        </p>
      )}
      {detail ? (
        <>
          <VerdictBanner verdict={detail.verdict} basis={item.judgement?.basis} low={item.judgement?.low} />
          <ReviewBoard detail={detail} canDecide={canDecide} previousText={previousText} progress={progress} />
        </>
      ) : (
        <p className="empty">이 건은 원문 대조 자료가 아직 없어요. 메일에서 값을 읽으면 여기에 원문과 추출값이 나란히 보여요.</p>
      )}
      <SavedAgreements agreements={getAgreements(id)} />
      <HistoryList events={getHistory(id)} />
    </section>
  );
}
