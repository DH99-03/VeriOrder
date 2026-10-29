import Link from "next/link";
import { redirect } from "next/navigation";
import { connection } from "next/server";
import { BottomTabs } from "@/web/components/BottomTabs";
import { GlobalKeys } from "@/web/components/GlobalKeys";
import { Icon } from "@/web/components/Icon";
import { Nav } from "@/web/components/Nav";
import { PageSearch } from "@/web/components/PageSearch";
import { SidebarHandle } from "@/web/components/SidebarHandle";
import { Wordmark } from "@/web/components/Wordmark";
import { ChatDrawer } from "@/web/features/chat/ChatDrawer";
import { loadInbox } from "@/web/data/inboxSource";
import { getOutbox } from "@/web/data/mockPanels";
import { getRole } from "@/web/data/session";
import { firstScreen, menuFor, tabsFor, type Role } from "@/web/domain/access";
import { formatReceivedAt, summarize } from "@/web/domain/inbox";
import { countByStatus } from "@/web/domain/outbound";
import { signOut } from "../login/actions";

// 헤더 사용자 알약에는 짧은 이름을 쓴다. 로그인 정보에는 이름이 없어서(역할만 읽음) 이름은 보이지 않는다.
const ROLE_SHORT: Record<Role, string> = { general: "일반 계정", executive: "경영 계정", admin: "관리자 계정" };

export default async function AppLayout({ children }: LayoutProps<"/">) {
  // 역할 읽기와 접수함 읽기는 서로 기다릴 필요가 없어 함께 시작한다(운영에서 각각 약 0.65초). 접수함은 RLS가 본인 건만 돌려준다.
  const [role, { items: inboxItems, testData }] = await Promise.all([getRole(), loadInbox()]);
  if (!role) redirect("/login");
  await connection(); // 오늘 접수 숫자는 요청 때마다 계산한다
  const summary = summarize(inboxItems, new Date());
  // 승인 대기함(발송 메일)과 Gmail 상태는 아직 가짜 자료라 시험 자료일 때만 보인다. 실제 DB를 읽을 때 가짜 숫자·상태를 보이지 않는다.
  const badges: Record<string, number | undefined> = {
    "/inbox": summary.pendingApproval,
    "/approvals": testData ? countByStatus(getOutbox(), "pending") : undefined,
  };
  const needs = summary.needsReview;
  const items = menuFor(role).map(({ path, label }) => ({ path, label, badge: badges[path] }));
  const isGeneral = role === "general";

  return (
    <div className="app-shell" data-sidebar="closed">
      <a className="skip" href="#main">본문으로 건너뛰기</a>
      <SidebarHandle />
      <aside id="sidebar" className="sidebar" aria-label="사이드바">
        <Wordmark href={firstScreen(role)} />
        <Nav items={items} />
        <div className="sidebar-foot">
          {testData && <span className="chip chip-test">시험 자료</span>}
          <form action={signOut}>
            <button type="submit" className="nav-logout">
              <Icon name="logout" />
              <span className="nav-label">로그아웃</span>
            </button>
          </form>
        </div>
      </aside>
      <div className="main-col">
        <header className="topbar">
          <Wordmark href={firstScreen(role)} />
          <PageSearch />
          <div className="topbar-end">
            {testData && <span className="chip chip-test">시험 자료</span>}
            {isGeneral && testData && (
              <span className="chip gmail-chip" role="status">
                ✉ Gmail 읽음 · {formatReceivedAt(new Date().toISOString()).replace(/^\d+\. \d+\. /, "")}
              </span>
            )}
            {isGeneral && (
              <Link href="/inbox?f=need" className="icon-button bell-link bell-phone" aria-label={`알림: 확인 필요 ${needs}건`}>
                <Icon name="bell" />
                {needs > 0 && <span className="tab-badge" aria-hidden="true">{needs}</span>}
              </Link>
            )}
            <span className="icon-button bell-web" role="img" aria-label="알림은 준비 중이에요">
              <Icon name="bell" />
            </span>
            <span className="user-chip">
              <span className="avatar" aria-hidden="true">{ROLE_SHORT[role].slice(0, 1)}</span>
              {ROLE_SHORT[role]}
            </span>
          </div>
        </header>
        <main id="main" className="content">{children}</main>
      </div>
      <BottomTabs tabs={tabsFor(role)} badges={{ "/approvals": badges["/approvals"], "/inbox": needs }} />
      {isGeneral && <GlobalKeys />}
      {isGeneral && <ChatDrawer />}
    </div>
  );
}
