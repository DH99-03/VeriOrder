import { getRole } from "@/web/data/session";
import { loadOrders } from "@/web/data/ordersSource";
import { canOpen } from "@/web/domain/access";
import { ordersToCsv } from "@/web/domain/orders";

// 주문 내보내기. 서버가 역할을 다시 확인한다(주문 화면을 열 수 없는 역할에는 내용을 보내지 않는다).
export async function GET() {
  const role = await getRole();
  if (!role || !canOpen(role, "/orders")) return new Response("권한이 없어요", { status: 403 });
  return new Response(ordersToCsv((await loadOrders()).orders), {
    headers: { "Content-Type": "text/csv; charset=utf-8", "Content-Disposition": 'attachment; filename="orders.csv"' },
  });
}
