import { Notice } from "@/web/components/Notice";
import { getInboxItems } from "@/web/data/mockInbox";
import { getOutbox } from "@/web/data/mockPanels";
import { getReview } from "@/web/data/mockReview";
import { countByStatus } from "@/web/domain/outbound";
import { requireAccess } from "@/web/features/auth/guard";
import { OutboxList } from "@/web/features/approvals/OutboxList";
import { RelatedPanel } from "@/web/features/approvals/RelatedPanel";
import { buildRows } from "@/web/features/inbox/rows";

export const metadata = { title: "승인 대기함" };

const NOTICES: Record<string, { text: string; urgent: boolean }> = {
  approved: { text: "발송을 승인했습니다 (시험 자료, 실제 메일은 나가지 않았습니다).", urgent: false },
  rejected: { text: "반려했습니다. 사유가 남았습니다.", urgent: false },
  reason: { text: "반려 사유를 입력해야 반려할 수 있습니다.", urgent: true },
  closed: { text: "이미 처리된 메일입니다. 다시 승인하거나 반려할 수 없습니다.", urgent: true },
};

export default async function Page({ searchParams }: PageProps<"/approvals">) {
  await requireAccess("/approvals");
  const { result, ref } = await searchParams;
  const refId = typeof ref === "string" ? ref : null;
  const refItem = refId ? getInboxItems().find((i) => i.id === refId) : undefined;
  const refRow = refItem ? buildRows([refItem], getReview)[0] : null;
  const mails = [...getOutbox()].sort((a, b) => Number(b.status === "pending") - Number(a.status === "pending"));
  const notice = typeof result === "string" ? NOTICES[result] : undefined;
  return (
    <section>
      <h1>승인 대기함</h1>
      <p className="muted">
        거래처로 나가는 메일은 AI·챗봇이 만든 초안도 여기서 승인해야 나갑니다. 승인 전에는 발송되지 않습니다. (시험 자료)
      </p>
      <p>
        <strong>승인 대기 {countByStatus(mails, "pending")}건</strong> · 발송 {countByStatus(mails, "sent")}건 · 반려{" "}
        {countByStatus(mails, "rejected")}건
      </p>
      {notice && <Notice {...notice} />}
      <div className={refId ? "split" : undefined}>
        <div>
          <OutboxList mails={mails} />
        </div>
        {refId && <RelatedPanel requestId={refId} row={refRow} />}
      </div>
    </section>
  );
}
