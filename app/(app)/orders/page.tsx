import { getOrders } from "@/web/data/mockOrders";
import { requireAccess } from "@/web/features/auth/guard";
import { OrderList } from "@/web/features/orders/Orders";

export const metadata = { title: "주문" };

export default async function Page() {
  await requireAccess("/orders");
  return (
    <section>
      <div className="actions" style={{ justifyContent: "space-between" }}>
        <h1>주문</h1>
        <a href="/orders/export" className="button-quiet" download>
          ⤓ 엑셀·CSV 내보내기
        </a>
      </div>
      <p className="muted">내가 접수한 메일로 등록된 주문이에요. 값이 바뀌면 이전 값은 지우지 않고 &ldquo;대체됨&rdquo;으로 남아요. (시험 자료)</p>
      <OrderList orders={getOrders()} />
    </section>
  );
}
