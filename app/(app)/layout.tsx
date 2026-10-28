import Link from "next/link";
import { redirect } from "next/navigation";
import { connection } from "next/server";
import { ChatPanel } from "@/web/components/ChatPanel";
import { GlobalKeys } from "@/web/components/GlobalKeys";
import { Nav } from "@/web/components/Nav";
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
  const pendingMails = countByStatus(getOutbox(), "pending");
  const badges: Record<string, number> = { "/inbox": summary.pendingApproval, "/approvals": pendingMails };
  const items = menuFor(role).map(({ path, label }) => ({ path, label, badge: badges[path] }));
  const isGeneral = role === "general";

  return (
    <div className="app">
      <a className="skip" href="#main">본문으로 건너뛰기</a>
      <header className="topbar">
        <Wordmark href={firstScreen(role)} />
        {isGeneral && (
          <>
            <nav aria-label="오늘 요약" className="summary-pills">
              <Link className="pill pill-alert" href="/inbox?f=need">확인 필요 {summary.needsReview}</Link>
              <Link className="pill" href="/inbox?f=requested">신청 {summary.pendingApproval}</Link>
              <Link className="pill" href="/inbox?f=today">오늘 접수 {summary.todayCount}</Link>
            </nav>
            <form action="/inbox" method="get" role="search" className="topbar-search">
              <label className="sr" htmlFor="global-search">거래처·품목·발주번호 검색</label>
              <input id="global-search" name="q" placeholder="/ 거래처·품목·발주번호 검색" />
            </form>
          </>
        )}
        <div className="topbar-end">
          {isGeneral && <ChatPanel />}
          <span className="chip">{ROLE_LABEL[role]}</span>
          <span className="chip chip-test">시험 자료</span>
          <form action={signOut}>
            <button type="submit" className="button-quiet">로그아웃</button>
          </form>
        </div>
      </header>
      <div className="body">
        <div className="rail">
          <Nav items={items} />
        </div>
        <main id="main" className="content">{children}</main>
      </div>
      {isGeneral && <GlobalKeys />}
    </div>
  );
}
