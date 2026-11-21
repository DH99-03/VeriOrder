import Link from "next/link";
import { connection } from "next/server";
import { Icon, type IconName } from "@/web/components/Icon";
import { loadCustomerLookup } from "@/web/data/customersSource";
import { Notice } from "@/web/components/Notice";
import { loadInbox } from "@/web/data/inboxSource";
import { countOrders } from "@/web/data/ordersSource";
import { getOutbox } from "@/web/data/mockPanels";
import { getReview } from "@/web/data/mockReview";
import { reviewLookup } from "@/web/domain/inboxFromDb";
import { recentItems, summarize, type InboxFilter } from "@/web/domain/inbox";
import { countByStatus } from "@/web/domain/outbound";
import { requireAccess } from "@/web/features/auth/guard";
import { RecentList } from "@/web/features/home/RecentList";
import { buildRows } from "@/web/features/inbox/rows";

export const metadata = { title: "홈" };

const PILLS: { key: Extract<InboxFilter, "all" | "need" | "requested">; label: string }[] = [
  { key: "all", label: "전체" },
  { key: "need", label: "확인 필요" },
  { key: "requested", label: "신청" },
];

// 홈(S-12): 바로가기 4칸과 최근 접수. 폰에서는 앱의 첫 화면이다. 건수는 모두 내 접수함 기준이다.
export default async function Page({ searchParams }: PageProps<"/home">) {
  await requireAccess("/home");
  await connection(); // 오늘 접수 같은 현재 시각 기준 값은 요청 때마다 계산한다
  const sp = await searchParams;
  const filter = PILLS.find((p) => p.key === sp.f)?.key ?? "all";
  const now = new Date();
  const { items: all, testData, error: loadError } = await loadInbox();
  const { count: orderCount } = await countOrders(); // 건수만 필요해서 주문 전체를 읽지 않는다
  const counts = summarize(all, now);
  const recent = recentItems(all, filter, now, 5);
  const rows = buildRows(recent, testData ? getReview : reviewLookup(recent), await loadCustomerLookup());

  const tiles: { href: string; label: string; icon: IconName; count: number | null; tone: number }[] = [
    { href: "/inbox", label: "접수함", icon: "inbox", count: counts.needsReview, tone: 0 },
    { href: "/approvals", label: "보낼 메일함", icon: "send", count: testData ? countByStatus(getOutbox(), "pending") : null, tone: 1 }, // 승인 대기함은 아직 가짜 저장소라 실제 DB에서는 숫자를 보이지 않는다
    { href: "/orders", label: "주문", icon: "box", count: null, tone: 2 },
    { href: "/analysis", label: "분석", icon: "chart", count: null, tone: 3 },
  ];

  return (
    <section>
      <h1 className="sr">홈</h1>
      {loadError && <Notice text={loadError} urgent />}
      <section className="card app-card" aria-labelledby="quick-title">
        <h2 id="quick-title" className="app-card-title">
          <Icon name="home" /> 바로가기
        </h2>
        <ul className="quick-tiles">
          {tiles.map((t) => (
            <li key={t.href}>
              <Link href={t.href} className="quick-tile">
                <span className={`quick-icon quick-icon-${t.tone}`}>
                  <Icon name={t.icon} />
                  {t.count ? <span className="tab-badge" aria-label={`${t.count}건`}>{t.count}</span> : null}
                </span>
                <span>{t.label}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section className="card app-card" aria-labelledby="recent-title">
        <div className="app-card-head">
          <h2 id="recent-title" className="app-card-title">
            <Icon name="refresh" /> 최근 접수
          </h2>
          <Link href="/inbox" className="app-more-link">전체 보기</Link>
        </div>
        <nav className="seg app-pills" aria-label="최근 접수 보기">
          {PILLS.map((p) => (
            <Link key={p.key} href={p.key === "all" ? "/home" : `/home?f=${p.key}`} aria-current={filter === p.key} className={p.key === "need" ? "seg-alert" : undefined}>
              {p.label}
              {p.key === "need" && counts.needsReview > 0 ? ` ${counts.needsReview}` : ""}
            </Link>
          ))}
        </nav>
        {all.length === 0 ? (
          <div className="empty">
            <Icon name="inbox" />
            <strong>아직 접수된 주문이 없어요</strong>
            <p>메일함을 연결하거나 .eml 파일을 올리면 AI가 읽어 줘요.</p>
            <div className="actions">
              <Link href="/settings/mail" className="button">Gmail 연결하기</Link>
              <Link href="/inbox#upload" className="button-quiet">.eml 올리기</Link>
            </div>
          </div>
        ) : (
          <RecentList rows={rows} />
        )}
        <p className="muted small">{orderCount === null ? "주문 건수를 불러오지 못했어요" : `주문 ${orderCount}건`}{testData && " · (시험 자료)"}</p>
      </section>
    </section>
  );
}
