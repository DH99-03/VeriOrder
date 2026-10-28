import Link from "next/link";
import { notFound } from "next/navigation";
import { getInboxItems } from "@/web/data/mockInbox";
import { getOrder } from "@/web/data/mockOrders";
import { getHistory } from "@/web/data/mockReview";
import { currentVersion } from "@/web/domain/orders";
import { requireAccess } from "@/web/features/auth/guard";
import { OrderDetail } from "@/web/features/orders/Orders";

export const metadata = { title: "주문 상세" };

export default async function Page({ params }: PageProps<"/orders/[id]">) {
  await requireAccess("/orders");
  const { id } = await params;
  const order = getOrder(id);
  if (!order) notFound();
  const inbox = getInboxItems();
  const requests = order.versions.map((v) => {
    const exists = inbox.some((i) => i.id === v.fromRequestId);
    return { requestId: v.fromRequestId, exists, history: exists ? getHistory(v.fromRequestId) : [] };
  });
  return (
    <section>
      <p>
        <Link href="/orders" className="touch-link">← 주문 목록으로</Link>
      </p>
      <h1>{order.orderNo}</h1>
      <p className="muted">
        {order.customerName} · {order.poNumber ?? "발주번호 없음"} · 현재 버전 {currentVersion(order)?.version} (시험 자료)
      </p>
      <OrderDetail order={order} requests={requests} />
    </section>
  );
}
