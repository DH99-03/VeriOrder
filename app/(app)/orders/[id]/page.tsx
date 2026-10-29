import Link from "next/link";
import { notFound } from "next/navigation";
import { loadOrder, loadOrderRequests } from "@/web/data/ordersSource";
import { currentVersion } from "@/web/domain/orders";
import { requireAccess } from "@/web/features/auth/guard";
import { OrderDetail } from "@/web/features/orders/Orders";

export const metadata = { title: "주문 상세" };

export default async function Page({ params }: PageProps<"/orders/[id]">) {
  await requireAccess("/orders");
  const { id } = await params;
  const loaded = await loadOrder(id);
  if (!loaded) notFound(); // 없는 주문, 남의 주문(행 단위 권한)은 같은 404
  const { order, testData } = loaded;
  const requests = await loadOrderRequests(order);
  return (
    <section>
      <p>
        <Link href="/orders" className="touch-link">← 주문 목록으로</Link>
      </p>
      <h1>{order.orderNo}</h1>
      <p className="muted">
        {order.customerName} · {order.poNumber ?? "발주번호 없음"} · 현재 버전 {currentVersion(order)?.version}{testData && " (시험 자료)"}
      </p>
      <OrderDetail order={order} requests={requests} />
    </section>
  );
}
