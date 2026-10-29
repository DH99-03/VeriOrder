import { Notice } from "@/web/components/Notice";
import { inboxMode } from "@/web/data/inboxSource";
import { getInboxItems } from "@/web/data/mockInbox";
import { getOutbox } from "@/web/data/mockPanels";
import { loadOutbox } from "@/web/data/outboxSource";
import { loadInbox } from "@/web/data/inboxSource";
import { composeOptions } from "@/web/domain/outboundCompose";
import { ComposeMail } from "@/web/features/approvals/ComposeMail";
import { getReview } from "@/web/data/mockReview";
import { countByStatus, OUTBOUND_LABEL } from "@/web/domain/outbound";
import { InboxTabs } from "@/web/features/inbox/InboxTabs";
import { requireAccess } from "@/web/features/auth/guard";
import { MailDetail, MailList, OutboxList } from "@/web/features/approvals/OutboxList";
import { RelatedPanel } from "@/web/features/approvals/RelatedPanel";
import { buildRows } from "@/web/features/inbox/rows";

export const metadata = { title: "보낼 메일함" };

const NOTICES: Record<string, { text: string; urgent: boolean }> = {
  approved: { text: "보내기를 승인했습니다. 서버의 발송 스위치가 꺼져 있어 실제 메일은 나가지 않고 상태만 바뀌었습니다.", urgent: false },
  sent: { text: "메일을 보냈습니다.", urgent: false },
  "send-failed": { text: "메일을 보내지 못했습니다. 아래 카드의 사유를 확인하고 해결한 뒤 \"다시 보내기\"를 눌러 주세요.", urgent: true },
  "needs-gmail": { text: "보낼 Gmail을 찾지 못했습니다. 설정의 메일 연결에서 Gmail을 연결(이미 연결했다면 보내기 권한을 허용해 다시 연결)한 뒤 다시 눌러 주세요. 메일은 바뀌지 않았습니다.", urgent: true },
  rejected: { text: "보내지 않기로 했습니다. 사유가 남았습니다.", urgent: false },
  reason: { text: "보내지 않는 사유를 입력해야 합니다.", urgent: true },
  closed: { text: "이미 처리된 메일입니다. 다시 보내거나 보내지 않을 수 없습니다.", urgent: true },
  saved: { text: "메일을 저장했습니다. 아래 '보내기 전' 목록에서 다듬고 보내세요.", urgent: false },
  gone: { text: "메일을 찾을 수 없습니다. 목록을 새로고침해 주세요.", urgent: true },
  login: { text: "로그인 정보를 확인하지 못했습니다. 다시 로그인한 뒤 눌러 주세요.", urgent: true },
  forbidden: { text: "보내기는 영업지원팀(일반) 계정만 할 수 있습니다. 계정 역할을 확인해 주세요.", urgent: true },
  invalid: { text: "제목이나 본문이 비어 있어 처리하지 못했습니다. 내용을 채우고 다시 눌러 주세요.", urgent: true },
  failed: { text: "처리하지 못했습니다. 잠시 뒤 다시 눌러 주세요. 계속되면 관리자에게 알려 주세요.", urgent: true },
};

export default async function Page({ searchParams }: PageProps<"/approvals">) {
  await requireAccess("/approvals");
  const live = (await inboxMode()) === "db"; // 실제 DB면 DB의 보낼 메일, 아니면 시험 자료
  const { result, ref, f, m } = await searchParams;
  const filter = f === "pending" || f === "approved" || f === "sent" || f === "failed" || f === "rejected" ? f : "all";
  const refId = typeof ref === "string" ? ref : null;
  const loaded = live ? await loadOutbox() : null;
  const refItem = refId && !live ? getInboxItems().find((i) => i.id === refId) : undefined;
  const refRow = refItem ? buildRows([refItem], getReview)[0] : null;
  const all = loaded ? loaded.mails : getOutbox();
  const mails = all.filter((m) => filter === "all" || m.status === filter).sort((a, b) => Number(b.status === "pending") - Number(a.status === "pending"));
  const customers = loaded ? loaded.customers : Object.fromEntries(getInboxItems().map((i) => [i.id, i.customerName]));
  const selectedMail = mails.find((x) => x.id === m) ?? mails[0];
  const keep = filter === "all" ? "" : `f=${filter}`;
  const notice = typeof result === "string" ? NOTICES[result] : undefined;
  return (
    <section>
      <h1 className="sr">보낼 메일함</h1>
      {loaded?.error && <Notice text={loaded.error} urgent />}
      {notice && <Notice {...notice} />}
      <div className="inbox-toolbar">
      <p className="muted small inbox-note">
        AI·챗봇이 만든 초안은 여기서 읽고 보내기를 눌러야 나갑니다. 보내기 전에는 발송되지 않습니다. 보내기 전에 제목과 본문을 마지막으로 다듬을 수 있습니다. {live ? "(서버의 발송 스위치가 켜져 있을 때만 실제로 보냅니다)" : "(시험 자료, 실제 메일은 나가지 않습니다)"}
      </p>
        <ComposeMail options={composeOptions((await loadInbox()).items)} />
      </div>
      {refId && !live ? (
        <div className="split">
          <div>
            <OutboxList mails={mails} customers={customers} selectedRequestId={refId} linkToInbox={live} />
          </div>
          <RelatedPanel requestId={refId} row={refRow} />
        </div>
      ) : (
        <div className="mail-split">
          <MailList
            mails={mails}
            customers={customers}
            selectedId={selectedMail?.id}
            base={keep}
            header={
              <InboxTabs
                main={[
                  { label: `전체 ${all.length}`, href: "/approvals", current: filter === "all" },
                  { label: `${OUTBOUND_LABEL.pending} ${countByStatus(all, "pending")}`, href: "/approvals?f=pending", current: filter === "pending", alert: true },
                  { label: `${OUTBOUND_LABEL.sent} ${countByStatus(all, "sent")}`, href: "/approvals?f=sent", current: filter === "sent" },
                  // 보내기에 실패한 메일은 "다시 보내기"를 눌러야 하므로 1건이라도 있으면 앞줄에 경고로 보인다
                  ...(countByStatus(all, "failed") > 0 || filter === "failed"
                    ? [{ label: `${OUTBOUND_LABEL.failed} ${countByStatus(all, "failed")}`, href: "/approvals?f=failed", current: filter === "failed", alert: true }]
                    : []),
                ]}
                more={[
                  { label: `${OUTBOUND_LABEL.approved} ${countByStatus(all, "approved")}`, href: "/approvals?f=approved", current: filter === "approved" },
                  { label: `${OUTBOUND_LABEL.rejected} ${countByStatus(all, "rejected")}`, href: "/approvals?f=rejected", current: filter === "rejected" },
                ]}
              />
            }
          />
          {selectedMail && <MailDetail key={selectedMail.id} mail={selectedMail} customer={customers[selectedMail.requestId] ?? null} linkToInbox={live} />}
        </div>
      )}
    </section>
  );
}
