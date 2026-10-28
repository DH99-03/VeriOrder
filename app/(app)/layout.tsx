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
import { firstScreen, menuFor, ROLE_LABEL, tabsFor } from "@/web/domain/access";
import { formatReceivedAt, summarize } from "@/web/domain/inbox";
import { countByStatus } from "@/web/domain/outbound";
import { signOut } from "../login/actions";

export default async function AppLayout({ children }: LayoutProps<"/">) {
  const role = await getRole();
  if (!role) redirect("/login");
  await connection(); // 오늘 접수 숫자는 요청 때마다 계산한다
  const summary = summarize((await loadInbox()).items, new Date());
  const badges: Record<string, number> = { "/inbox": summary.pendingApproval, "/approvals": countByStatus(getOutbox(), "pending") };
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
          <span className="chip chip-test">시험 자료</span>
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
          <PageSearch />
          <div className="topbar-end">
            {isGeneral && (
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
              <span className="avatar" aria-hidden="true">{ROLE_LABEL[role].slice(0, 1)}</span>
              {ROLE_LABEL[role]}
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
