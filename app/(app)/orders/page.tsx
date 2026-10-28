import { getOrders } from "@/web/data/mockOrders";
import { requireAccess } from "@/web/features/auth/guard";
import { OrderList } from "@/web/features/orders/Orders";

export const metadata = { title: "주문" };

export default async function Page() {
  await requireAccess("/orders");
  return (
    <section>
      <h1>주문</h1>
      <p className="muted">내가 접수한 메일로 등록된 주문입니다. 값이 바뀌면 이전 값은 지우지 않고 &ldquo;대체됨&rdquo;으로 남습니다. (시험 자료)</p>
      <OrderList orders={getOrders()} />
    </section>
  );
}
