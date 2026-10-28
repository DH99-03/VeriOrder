import Link from "next/link";
import { connection } from "next/server";
import { Notice } from "@/web/components/Notice";
import { Toast } from "@/web/components/Toast";
import { getInboxItems } from "@/web/data/mockInbox";
import { getOrders } from "@/web/data/mockOrders";
import { getReview } from "@/web/data/mockReview";
import { filterInbox, formatReceivedAt, isInboxFilter, isSortKey, pageOf, sortInboxBy, summarize, type InboxFilter } from "@/web/domain/inbox";
import { requireAccess } from "@/web/features/auth/guard";
import { GmailStatus } from "@/web/features/inbox/GmailStatus";
import { InboxTable } from "@/web/features/inbox/InboxTable";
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
  const sortKey = isSortKey(sp.s) ? sp.s : null;
  const sortDir = sp.d === "desc" ? "desc" : "asc";
  const now = new Date();

  const all = getInboxItems();
  const counts = summarize(all, now);
  const tabs: { key: InboxFilter; label: string; count: number; alert?: boolean }[] = [
    { key: "all", label: "전체", count: all.length },
    { key: "need", label: "확인 필요", count: counts.needsReview, alert: true },
    { key: "requested", label: "신청", count: counts.pendingApproval },
    { key: "today", label: "오늘 접수", count: counts.todayCount },
    { key: "done", label: "완료", count: all.filter((i) => i.status === "done").length },
  ];
  const found = sortInboxBy(filterInbox(all, filter, query, now), sortKey, sortDir);
  const paged = pageOf(found, Number(text(sp.p)), PAGE_SIZE);
  const rows = buildRows(paged.items, getReview);
  const result = text(sp.result);
  const orderNo = text(sp.order);
  const order = orderNo ? getOrders().find((o) => o.orderNo === orderNo) : undefined;
  const base = new URLSearchParams({ ...(filter !== "all" ? { f: filter } : {}), ...(query ? { q: query } : {}) });
  const pageHref = (p: number) => {
    const params = new URLSearchParams(base);
    if (sortKey) {
      params.set("s", sortKey);
      params.set("d", sortDir);
    }
    if (p > 1) params.set("p", String(p));
    return `/inbox${params.size ? `?${params}` : ""}`;
  };
  const first = (paged.page - 1) * PAGE_SIZE + 1;

  return (
    <section>
      <div className="page-head">
        <h1>접수함</h1>
        <nav className="seg" aria-label="접수 건 보기">
          {tabs.map((t) => (
            <Link key={t.key} href={t.key === "all" ? "/inbox" : `/inbox?f=${t.key}`} aria-current={filter === t.key} className={t.alert ? "seg-alert" : undefined}>
              {t.label} {t.count}
            </Link>
          ))}
        </nav>
        <p className="head-summary">
          <strong className="need-count">확인 필요 {counts.needsReview}건</strong> · 전체 {all.length}건
        </p>
      </div>
      <p className="muted">내 접수함이에요. 내가 올린 메일과 내가 연결한 Gmail로 온 메일만 보여요. (시험 자료)</p>
      {result === "approved" && (
        <Toast text={`${orderNo || "주문"} 등록됐어요`} href={order ? `/orders/${encodeURIComponent(order.id)}` : "/orders"} linkLabel="보기" />
      )}
      {result === "rejected" && <Notice text="반려했어요. 사유는 처리 기록에 남았어요." />}
      <GmailStatus checkedAt={formatReceivedAt(now.toISOString())} />
      <UploadForm result={result} />
      {query && (
        <p className="filters">
          <span className="pill">검색: &ldquo;{query}&rdquo;</span>
          <Link href="/inbox" className="button-quiet">전체 보기</Link>
        </p>
      )}
      {found.length === 0 ? (
        <div className="empty">
          <strong>{filter === "all" && !query ? "아직 접수된 주문이 없어요" : "조건에 맞는 접수 건이 없어요"}</strong>
          <p>메일함을 연결하거나 .eml 파일을 올리면 AI가 읽어 줘요.</p>
          <div className="actions">
            <Link href="/settings" className="button">메일함 연결하기</Link>
            <span className="button-quiet" aria-disabled="true">샘플 체험(준비 중)</span>
          </div>
        </div>
      ) : (
        <>
          <p className="muted small">품목·수량·단위는 AI가 읽은 값이라 확인 전이에요(추출값, 미확인). 행을 누르면 그 자리에서 펼쳐져요.</p>
          <div className="card">
            <InboxTable rows={rows} sort={{ key: sortKey, dir: sortDir, base: base.toString() }} />
          </div>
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
