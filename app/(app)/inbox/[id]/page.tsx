import Link from "next/link";
import { notFound } from "next/navigation";
import { Notice } from "@/web/components/Notice";
import { StageChip, StatusChip } from "@/web/components/Chips";
import { Toast } from "@/web/components/Toast";
import { loadInbox } from "@/web/data/inboxSource";
import { loadReview } from "@/web/data/reviewSource";
import { loadOrders } from "@/web/data/ordersSource";
import { formatReceivedAt, needsAttention, sortInbox } from "@/web/domain/inbox";
import { REQUEST_STATUS_LABEL } from "@/web/domain/requestLabels";
import { requireAccess } from "@/web/features/auth/guard";
import { HistoryList, VerdictBanner } from "@/web/features/review/Parts";
import { SavedAgreements } from "@/web/features/review/SavedAgreements";
import { loadAgreements } from "@/web/data/agreementsSource";
import { ReviewBoard } from "@/web/features/review/ReviewBoard";

export const metadata = { title: "원문 대조 확인" };

const NOTICES: Record<string, { text: string; urgent: boolean }> = {
  blocked: { text: "비어 있는 필수 값이 있어 승인하지 못했어요. 값을 채우고 다시 눌러 주세요.", urgent: true },
  reason: { text: "반려 사유를 입력해야 반려할 수 있어요.", urgent: true },
  closed: { text: "이미 처리된 건이라 다시 열 수 없어요. 고칠 내용은 새로 신청하세요.", urgent: true },
  "draft-invalid": { text: "제목과 본문을 입력해 주세요.", urgent: true },
  "mail-sent": { text: "질문 메일을 승인했어요 (시험 자료, 실제 메일은 나가지 않았어요).", urgent: false },
  "mail-saved": { text: "질문 메일 초안을 승인 대기함에 남겼어요. 승인 전에는 발송되지 않아요.", urgent: false },
  "mail-unavailable": { text: "질문 메일 보내기는 아직 실제 서버와 연결되지 않았어요. 연결되면 여기서 쓸 수 있어요.", urgent: true },
  "invalid-lines": { text: "값이 올바르지 않아 등록하지 못했어요. 품목이 상품 목록에 있는지, 수량·단가가 숫자인지 확인해 주세요.", urgent: true },
  invalid: { text: "서버가 값을 받아들이지 못했어요. 수량·단위·품목을 확인한 뒤 '등록 다시 시도'를 눌러 주세요. 승인까지 된 건은 상태가 \"승인\"에 남아 있어요.", urgent: true },
  login: { text: "로그인 정보를 확인하지 못했어요. 다시 로그인한 뒤 눌러 주세요.", urgent: true },
  forbidden: { text: "승인·반려는 영업지원팀(일반) 계정만 할 수 있어요. 계정 역할을 확인해 주세요.", urgent: true },
  failed: { text: "처리하지 못했어요. 잠시 뒤 다시 눌러 주세요. 계속되면 관리자에게 알려 주세요.", urgent: true },
};

const text = (value: string | string[] | undefined) => (typeof value === "string" ? value : "");

export default async function Page({ params, searchParams }: PageProps<"/inbox/[id]">) {
  await requireAccess("/inbox");
  const { id } = await params;
  const sp = await searchParams;
  const loaded = await loadReview(id);
  if (!loaded) notFound(); // 없는 건, 남의 접수 건(DB의 행 단위 권한)은 같은 404
  const { item, detail, history, customers, unitsByProduct, testData } = loaded;
  const { items } = await loadInbox();
  const saved = await loadAgreements(id);
  const result = text(sp.result);
  const notice = NOTICES[result];
  const orderNo = text(sp.order);
  const order = orderNo ? (await loadOrders()).orders.find((o) => o.orderNo === orderNo) : undefined;
  const canDecide = item.status === "requested";
  // 승인까지 됐는데 주문 등록이 끝나지 않은 건(상태 승인·처리 중)은 값을 고쳐 등록만 다시 보낼 수 있다. 반려는 할 수 없다.
  const canRetry = !testData && (item.status === "approved" || item.status === "processing");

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
        {item.customerName ?? "거래처 미식별"} · {item.sender} · 받은 시각 {formatReceivedAt(item.receivedAt)}{testData && " (시험 자료)"}
      </p>
      <p>
        <StatusChip status={item.status} /> <StageChip stage={item.stage} />
        {item.reason && <span className="muted"> ({item.reason})</span>}
      </p>
      {canRetry && <Notice text="이 건은 승인까지 됐지만 주문 등록이 끝나지 않았어요. 값을 확인하고 '등록 다시 시도'를 눌러 주세요." />}
      {!canDecide && !canRetry && (
        <p className="muted">
          이 건은 이미 &ldquo;{REQUEST_STATUS_LABEL[item.status]}&rdquo; 상태예요. 반려·완료된 건은 열람만 할 수 있어요.{" "}
          <Link href="/inbox">목록으로</Link>
        </p>
      )}
      {detail ? (
        <>
          <VerdictBanner verdict={detail.verdict} basis={item.judgement?.basis} low={item.judgement?.low} />
          <ReviewBoard detail={detail} canDecide={canDecide || canRetry} retry={canRetry} previousText={previousText} progress={progress} customers={testData ? undefined : customers.map((c) => c.name)} unitsByProduct={unitsByProduct} />
        </>
      ) : (
        <p className="empty">이 건은 원문 대조 자료가 아직 없어요. 메일에서 값을 읽으면 여기에 원문과 추출값이 나란히 보여요.</p>
      )}
      {saved.error && <Notice text={saved.error} urgent />}
      <SavedAgreements agreements={saved.agreements} testData={saved.testData} />
      <HistoryList events={history} />
    </section>
  );
}
