import { getCustomerInfo } from "@/web/data/mockCustomers";
import { getInboxItems } from "@/web/data/mockInbox";
import { getOrder, getOrders } from "@/web/data/mockOrders";
import { getHistory } from "@/web/data/mockReview";
import { listOrders } from "@/web/domain/orders";
import { requireAccess } from "@/web/features/auth/guard";
import { PipelineBar } from "@/web/features/inbox/PipelineBar";
import { OrderList } from "@/web/features/orders/Orders";
import { OrderPanel } from "@/web/features/orders/OrderPanel";

export const metadata = { title: "주문" };

export default async function Page({ searchParams }: PageProps<"/orders">) {
  await requireAccess("/orders");
  const { q, o, v } = await searchParams;
  const version = v === "new" || v === "revised" ? v : "all";
  const query = typeof q === "string" ? q.slice(0, 50) : "";
  const allOrders = getOrders();
  const isRevised = (order: (typeof allOrders)[number]) => order.versions.length > 1;
  const orders = listOrders(allOrders, query).filter((order) => version === "all" || (version === "revised") === isRevised(order));
  const revisedCount = allOrders.filter(isRevised).length;
  const pct = (n: number) => (allOrders.length === 0 ? 0 : Math.round((n / allOrders.length) * 100));
  const customers = Object.fromEntries(
    allOrders.map((order) => [order.customerName, getCustomerInfo(order.customerName) ?? undefined]),
  );
  const picked = typeof o === "string" ? getOrder(o) : undefined;
  const inbox = getInboxItems();
  const requests = (picked?.versions ?? []).map((v) => {
    const exists = inbox.some((i) => i.id === v.fromRequestId);
    return { requestId: v.fromRequestId, exists, history: exists ? getHistory(v.fromRequestId) : [] };
  });
  const keep = new URLSearchParams({ ...(query ? { q: query } : {}), ...(version !== "all" ? { v: version } : {}) });
  const closeHref = keep.size ? `/orders?${keep}` : "/orders";
  return (
    <section>
      <div className="actions" style={{ justifyContent: "space-between" }}>
        <h1>주문</h1>
        <a href="/orders/export" className="button-quiet" download>
          ⤓ 엑셀·CSV 내보내기
        </a>
      </div>
      <p className="muted">내가 접수한 메일로 등록된 주문이에요. 최근에 등록한 순서예요. 값이 바뀌면 이전 값은 지우지 않고 &ldquo;대체됨&rdquo;으로 남아요. (시험 자료)</p>
      <PipelineBar
        label="주문 이력"
        stages={[
          { label: "신규 등록", count: allOrders.length - revisedCount, pct: pct(allOrders.length - revisedCount), icon: "box", href: "/orders?v=new", current: version === "new" },
          { label: "수정 반영", count: revisedCount, pct: pct(revisedCount), icon: "refresh", href: "/orders?v=revised", current: version === "revised" },
        ]}
        summary={[
          { label: `전체 ${allOrders.length}건`, href: "/orders", current: version === "all" },
          { label: `거래처 ${new Set(allOrders.map((order) => order.customerName)).size}곳`, href: "/orders", current: false },
        ]}
      />
      <form method="get" role="search" className="field order-search">
        <label htmlFor="order-search">주문 찾기 (주문번호·거래처·발주번호·품목)</label>
        <input id="order-search" name="q" defaultValue={query} />
      </form>
      <div className={picked ? "split" : undefined}>
        <div>
          {query && orders.length === 0 ? <p className="empty">&ldquo;{query}&rdquo;에 맞는 주문이 없어요.</p> : <OrderList orders={orders} customers={customers} selectedId={picked?.id} query={query} />}
        </div>
        {picked && <OrderPanel order={picked} requests={requests} closeHref={closeHref} />}
      </div>
    </section>
  );
}
