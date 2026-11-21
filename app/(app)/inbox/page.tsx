import Link from "next/link";
import { connection } from "next/server";
import { Icon } from "@/web/components/Icon";
import { Notice } from "@/web/components/Notice";
import { Toast } from "@/web/components/Toast";
import { loadCustomerLookup } from "@/web/data/customersSource";
import { LIMIT, loadInbox } from "@/web/data/inboxSource";
import { reviewLookup, truncationNotice } from "@/web/domain/inboxFromDb";
import { loadOrders } from "@/web/data/ordersSource";
import { getReview } from "@/web/data/mockReview";
import { filterInbox, formatReceivedAt, isInboxFilter, isSortOption, pageOf, sortInboxBy, summarize } from "@/web/domain/inbox";
import { pipelineStages, rejectedCount } from "@/web/domain/pipeline";
import { requireAccess } from "@/web/features/auth/guard";
import { GmailStatus } from "@/web/features/inbox/GmailStatus";
import { InboxCards } from "@/web/features/inbox/InboxCards";
import { InboxTabs } from "@/web/features/inbox/InboxTabs";
import { SortSelect } from "@/web/features/inbox/SortSelect";
import { UploadForm } from "@/web/features/inbox/UploadForm";
import { buildRows } from "@/web/features/inbox/rows";

export const metadata = { title: "접수함" };

const PAGE_SIZE = 15;
const text = (value: string | string[] | undefined) => (typeof value === "string" ? value : "");

export default async function Page({ searchParams }: PageProps<"/inbox">) {
  await requireAccess("/inbox");
  await connection(); // 오늘 접수 같은 현재 시각 기준 값은 요청 때마다 계산한다
  const sp = await searchParams;
  const filter = isInboxFilter(sp.f) ? sp.f : "all";
  const query = text(sp.q);
  const sort = isSortOption(sp.o) ? sp.o : "attention";
  const now = new Date();

  const { items: all, testData, error: loadError, truncatedTotal } = await loadInbox();
  const truncatedNote = truncationNotice(truncatedTotal, LIMIT);
  const counts = summarize(all, now);
  const found = sortInboxBy(filterInbox(all, filter, query, now), sort);
  const paged = pageOf(found, Number(text(sp.p)), PAGE_SIZE);
  const rows = buildRows(paged.items, testData ? getReview : reviewLookup(paged.items), await loadCustomerLookup());
  const result = text(sp.result);
  const orderNo = text(sp.order);
  const order = orderNo ? (await loadOrders()).orders.find((o) => o.orderNo === orderNo) : undefined;
  const base = new URLSearchParams({ ...(filter !== "all" ? { f: filter } : {}), ...(query ? { q: query } : {}) });
  const pageHref = (p: number) => {
    const params = new URLSearchParams(base);
    if (sort !== "attention") params.set("o", sort);
    if (p > 1) params.set("p", String(p));
    return `/inbox${params.size ? `?${params}` : ""}`;
  };
  const first = (paged.page - 1) * PAGE_SIZE + 1;
  const stages = pipelineStages(all);
  const stageCount = (status: string) => stages.find((st) => st.status === status)?.count ?? 0;
  const tabsMain = [
    { label: `전체 ${all.length}`, href: "/inbox", current: filter === "all" },
    { label: `확인 필요 ${counts.needsReview}`, href: "/inbox?f=need", current: filter === "need", alert: true },
    { label: `신청 ${stageCount("requested")}`, href: "/inbox?f=requested", current: filter === "requested" },
  ];
  const tabsMore = [
    { label: `승인 ${stageCount("approved")}`, href: "/inbox?f=approved", current: filter === "approved" },
    { label: `처리 중 ${stageCount("processing")}`, href: "/inbox?f=processing", current: filter === "processing" },
    { label: `완료 ${stageCount("done")}`, href: "/inbox?f=done", current: filter === "done" },
    { label: `반려 ${rejectedCount(all)}`, href: "/inbox?f=rejected", current: filter === "rejected" },
    { label: `오늘 접수 ${counts.todayCount}`, href: "/inbox?f=today", current: filter === "today" },
  ];

  return (
    <section>
      <h1 className="sr">접수함</h1>
      {result === "approved" && (
        <Toast text={`${orderNo || "주문"} 등록됐어요`} href={order ? `/orders/${encodeURIComponent(order.id)}` : "/orders"} linkLabel="보기" />
      )}
      {result === "rejected" && <Notice text="반려했어요. 사유는 처리 기록에 남았어요." />}
      {loadError && <Notice text={loadError} />}
      {truncatedNote && <Notice text={truncatedNote} />}
      <div className="inbox-toolbar">
      <p className="muted small inbox-note">내 접수함이에요. 내가 올린 메일과 내가 연결한 Gmail로 온 메일만 보여요.{testData && " (시험 자료)"}</p>
        {testData && <GmailStatus checkedAt={formatReceivedAt(now.toISOString())} />}
        <SortSelect value={sort} base={base.toString()} />
        <UploadForm result={result} />
      </div>
      {query && (
        <p className="filters">
          <span className="pill">검색: &ldquo;{query}&rdquo;</span>
          <Link href="/inbox" className="button-quiet">전체 보기</Link>
        </p>
      )}
      {found.length === 0 ? (
        <div className="inbox-empty">
          <InboxTabs main={tabsMain} more={tabsMore} />
        <div className="empty">
          <Icon name="inbox" />
          <strong>{filter === "all" && !query ? "아직 접수된 주문이 없어요" : "조건에 맞는 접수 건이 없어요"}</strong>
          <p>메일함을 연결하거나 .eml 파일을 올리면 AI가 읽어 줘요.</p>
          <div className="actions">
            <Link href="/settings/mail" className="button">Gmail 연결하기</Link>
            <Link href="#upload" className="button-quiet">.eml 올리기</Link>
          </div>
        </div>
        </div>
      ) : (
        <>
          <p className="muted small inbox-after">품목·수량·단위는 AI가 읽은 값이라 확인 전이에요(추출값, 미확인). 카드를 누르면 원문이 그 자리에서 펼쳐져요.</p>
          <InboxCards rows={rows} defaultOpenId={text(sp.open)} header={<InboxTabs main={tabsMain} more={tabsMore} />} />
          <nav className="pager" aria-label="쪽 이동">
            <span className="muted">
              {first}–{first + rows.length - 1} / 전체 {found.length}건
            </span>
            <span className="pager-links">
              {paged.page > 1 ? <Link href={pageHref(paged.page - 1)} className="button-quiet">이전</Link> : <span className="button-quiet" aria-disabled="true">이전</span>}
              <span>{paged.page} / {paged.pages}쪽</span>
              {paged.page < paged.pages ? <Link href={pageHref(paged.page + 1)} className="button-quiet">다음</Link> : <span className="button-quiet" aria-disabled="true">다음</span>}
            </span>
          </nav>
          <p className="keys">
            <kbd>Tab</kbd> 다음 칸 · <kbd>J</kbd>/<kbd>K</kbd> 행 이동 · <kbd>Enter</kbd> 펼치기 · <kbd>Ctrl+Enter</kbd> 승인 후 다음 · <kbd>/</kbd> 검색 (입력칸 밖에서만)
          </p>
        </>
      )}
    </section>
  );
}
