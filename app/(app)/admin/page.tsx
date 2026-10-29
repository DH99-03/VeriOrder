import { Notice } from "@/web/components/Notice";
import { NotReady } from "@/web/components/NotReady";
import { inboxMode } from "@/web/data/inboxSource";
import { getInboxItems } from "@/web/data/mockInbox";
import { getMembers, getOutbox } from "@/web/data/mockPanels";
import { getHistory } from "@/web/data/mockReview";
import { countBy } from "@/web/domain/members";
import { countByStatus } from "@/web/domain/outbound";
import { requireAccess } from "@/web/features/auth/guard";
import { HistoryLog, MemberList, Stats } from "@/web/features/admin/AdminPanels";

export const metadata = { title: "관리자" };

export default async function Page({ searchParams }: PageProps<"/admin">) {
  await requireAccess("/admin");
  // shortcut: 집계·회원 목록·요청 기록은 아직 가짜 자료다. 실제 DB로 로그인하면 가짜 숫자 대신 준비 중 안내만 보이고, 연결할 때 이 분기를 지운다.
  if ((await inboxMode()) === "db") return <NotReady title="관리자" text="회원·역할, 집계, 요청 기록은 아직 실제 DB와 연결되지 않았어요. 연결되면 여기서 확인할 수 있어요." backHref="/more" backLabel="더보기로" />;
  const { result } = await searchParams;
  const items = getInboxItems();
  const outbox = getOutbox();
  const events = items
    .flatMap((item) => getHistory(item.id).map((event) => ({ ...event, requestId: item.id })))
    .sort((a, b) => b.at.localeCompare(a.at));

  return (
    <section>
      <h1>관리자</h1>
      <p className="muted">회원·역할 변경과 집계·요청 기록 확인만 합니다. 주문 승인·업로드·회사 설정은 일반 역할의 일입니다. (시험 자료)</p>
      {result === "changed" && <Notice text="역할을 바꿨습니다." />}
      {result === "error" && (
        <Notice text="역할을 바꾸지 못했습니다. 마지막 관리자는 다른 역할로 바꿀 수 없습니다." urgent />
      )}
      {result === "invalid" && <Notice text="요청 값이 올바르지 않습니다." urgent />}
      <Stats
        byStatus={countBy(items, (i) => i.status)}
        total={items.length}
        pendingMails={countByStatus(outbox, "pending")}
        sentMails={countByStatus(outbox, "sent")}
      />
      <MemberList members={getMembers()} />
      <HistoryLog events={events} />
    </section>
  );
}
