import { Notice } from "@/web/components/Notice";
import { EVENT_LIMIT, loadAdmin } from "@/web/data/adminSource";
import { inboxMode } from "@/web/data/inboxSource";
import { getInboxItems } from "@/web/data/mockInbox";
import { getMembers, getOutbox } from "@/web/data/mockPanels";
import { getHistory } from "@/web/data/mockReview";
import { countBy } from "@/web/domain/members";
import { countByStatus } from "@/web/domain/outbound";
import { requireAccess } from "@/web/features/auth/guard";
import { HistoryLog, MemberList, Stats } from "@/web/features/admin/AdminPanels";

export const metadata = { title: "관리자" };

const NOTICES: Record<string, { text: string; urgent: boolean }> = {
  changed: { text: "역할을 바꿨습니다.", urgent: false },
  error: { text: "역할을 바꾸지 못했습니다. 마지막 관리자는 다른 역할로 바꿀 수 없습니다.", urgent: true },
  missing: { text: "회원을 찾을 수 없어요. 새로고침한 뒤 다시 시도해 주세요.", urgent: true },
  invalid: { text: "요청 값이 올바르지 않습니다.", urgent: true },
  failed: { text: "역할을 바꾸지 못했어요. 잠시 뒤 다시 시도해 주세요. 계속되면 관리자(서비스 개발자)에게 알려 주세요.", urgent: true },
};

export default async function Page({ searchParams }: PageProps<"/admin">) {
  await requireAccess("/admin");
  const { result } = await searchParams;
  const notice = typeof result === "string" ? NOTICES[result] : undefined;
  const intro = "회원·역할 변경과 집계·요청 기록 확인만 합니다. 주문 승인·업로드·회사 설정은 일반 역할의 일입니다.";

  // 실제 DB로 로그인하면 DB에서 읽고, 개발용 가짜 로그인(시험 자료 모드)에서는 가짜 자료를 그대로 보인다.
  if ((await inboxMode()) === "db") {
    const { summary, members, events, failed } = await loadAdmin();
    return (
      <section>
        <h1>관리자</h1>
        <p className="muted">{intro}</p>
        {notice && <Notice {...notice} />}
        {failed.length > 0 && <Notice text={`읽지 못한 부분이 있어요: ${failed.join(", ")}. 새로고침해도 같으면 관리자(서비스 개발자)에게 알려 주세요.`} urgent />}
        {summary && <Stats byStatus={summary.byStatus} total={summary.total} today={summary.today} mismatch={summary.mismatch} testData={false} />}
        <div className="admin-cols">
          {!failed.includes("회원 목록") && <MemberList members={members} masked />}
          {!failed.includes("요청 기록") && <HistoryLog events={events} />}
        </div>
        {events.length === EVENT_LIMIT && <p className="muted">요청 기록은 최근 {EVENT_LIMIT}건까지만 보여요.</p>}
      </section>
    );
  }

  const items = getInboxItems();
  const outbox = getOutbox();
  const events = items
    .flatMap((item) => getHistory(item.id).map((event) => ({ ...event, requestId: item.id })))
    .sort((a, b) => b.at.localeCompare(a.at));

  return (
    <section>
      <h1>관리자</h1>
      <p className="muted">{intro} (시험 자료)</p>
      {notice && <Notice {...notice} />}
      <Stats
        byStatus={countBy(items, (i) => i.status)}
        total={items.length}
        mail={{ pending: countByStatus(outbox, "pending"), sent: countByStatus(outbox, "sent") }}
        testData
      />
      <div className="admin-cols">
        <MemberList members={getMembers()} />
        <HistoryLog events={events} />
      </div>
    </section>
  );
}
