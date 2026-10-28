import { redirect } from "next/navigation";
import { connection } from "next/server";
import { ChatPanel } from "@/web/components/ChatPanel";
import { GlobalKeys } from "@/web/components/GlobalKeys";
import { Icon } from "@/web/components/Icon";
import { Nav } from "@/web/components/Nav";
import { SidebarToggle } from "@/web/components/SidebarToggle";
import { Wordmark } from "@/web/components/Wordmark";
import { getInboxItems } from "@/web/data/mockInbox";
import { getOutbox } from "@/web/data/mockPanels";
import { getRole } from "@/web/data/devSession";
import { firstScreen, menuFor, ROLE_LABEL } from "@/web/domain/access";
import { summarize } from "@/web/domain/inbox";
import { countByStatus } from "@/web/domain/outbound";
import { signOut } from "../login/actions";

export default async function AppLayout({ children }: LayoutProps<"/">) {
  const role = await getRole();
  if (!role) redirect("/login");
  await connection(); // 오늘 접수 숫자는 요청 때마다 계산한다
  const summary = summarize(getInboxItems(), new Date());
  const badges: Record<string, number> = { "/inbox": summary.pendingApproval, "/approvals": countByStatus(getOutbox(), "pending") };
  const items = menuFor(role).map(({ path, label }) => ({ path, label, badge: badges[path] }));
  const isGeneral = role === "general";

  return (
    <div className="app-shell">
      <a className="skip" href="#main">본문으로 건너뛰기</a>
      <aside className="sidebar">
        <Wordmark href={firstScreen(role)} />
        <SidebarToggle />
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
          {isGeneral && (
            <form action="/inbox" method="get" role="search" className="topbar-search">
              <label className="sr" htmlFor="global-search">거래처·품목·발주번호 검색</label>
              <Icon name="search" />
              <input id="global-search" name="q" placeholder="/ 거래처·품목·발주번호 검색" />
            </form>
          )}
          <div className="topbar-end">
            {isGeneral && <ChatPanel />}
            <span className="icon-button" role="img" aria-label="알림은 준비 중이에요">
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
      {isGeneral && <GlobalKeys />}
    </div>
  );
}
