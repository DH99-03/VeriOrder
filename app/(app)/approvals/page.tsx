import { Notice } from "@/web/components/Notice";
import { NotReady } from "@/web/components/NotReady";
import { inboxMode } from "@/web/data/inboxSource";
import { getInboxItems } from "@/web/data/mockInbox";
import { getOutbox } from "@/web/data/mockPanels";
import { getReview } from "@/web/data/mockReview";
import { countByStatus, OUTBOUND_LABEL, type OutboundStatus } from "@/web/domain/outbound";
import type { IconName } from "@/web/components/Icon";
import { PipelineBar } from "@/web/features/inbox/PipelineBar";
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
  // shortcut: 발송 메일(승인 대기함)은 아직 가짜 저장소다. 실제 DB로 로그인하면 가짜 목록 대신 준비 중 안내만 보이고, 연결할 때 이 분기를 지운다.
  if ((await inboxMode()) === "db") return <NotReady title="승인 대기함" text="거래처로 나가는 메일의 승인은 아직 실제 서버와 연결되지 않았어요. 연결되면 여기서 승인하고, 승인 전에는 아무 메일도 나가지 않아요." />;
  const { result, ref, f } = await searchParams;
  const filter = f === "pending" || f === "approved" || f === "sent" || f === "rejected" ? f : "all";
  const refId = typeof ref === "string" ? ref : null;
  const refItem = refId ? getInboxItems().find((i) => i.id === refId) : undefined;
  const refRow = refItem ? buildRows([refItem], getReview)[0] : null;
  const all = getOutbox();
  const mails = all.filter((m) => filter === "all" || m.status === filter).sort((a, b) => Number(b.status === "pending") - Number(a.status === "pending"));
  const customers = Object.fromEntries(getInboxItems().map((i) => [i.id, i.customerName]));
  const pct = (n: number) => (all.length === 0 ? 0 : Math.round((n / all.length) * 100));
  const STAGES: [OutboundStatus, IconName][] = [["pending", "send"], ["approved", "check"], ["sent", "check"]];
  const notice = typeof result === "string" ? NOTICES[result] : undefined;
  return (
    <section>
      <h1>승인 대기함</h1>
      <p className="muted">
        거래처로 나가는 메일은 AI·챗봇이 만든 초안도 여기서 승인해야 나갑니다. 승인 전에는 발송되지 않습니다. (시험 자료)
      </p>
      <PipelineBar
        label="발송 단계"
        stages={STAGES.map(([status, icon]) => ({ label: OUTBOUND_LABEL[status], count: countByStatus(all, status), pct: pct(countByStatus(all, status)), icon, href: `/approvals?f=${status}`, current: filter === status }))}
        summary={[
          { label: `승인 대기 ${countByStatus(all, "pending")}건`, href: "/approvals?f=pending", current: filter === "pending", alert: true },
          { label: `전체 ${all.length}건`, href: "/approvals", current: filter === "all" },
        ]}
        side={{ label: "반려", count: countByStatus(all, "rejected"), href: "/approvals?f=rejected", current: filter === "rejected" }}
      />
      {notice && <Notice {...notice} />}
      <div className={refId ? "split" : undefined}>
        <div>
          <OutboxList mails={mails} customers={customers} selectedRequestId={refId} />
        </div>
        {refId && <RelatedPanel requestId={refId} row={refRow} />}
      </div>
    </section>
  );
}
