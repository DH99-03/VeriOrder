import { addVersion, currentVersion, type Order, type OrderItemView } from "../domain/orders";
import type { ReviewLine } from "../domain/review";

const HOUR = 3_600_000;
const ago = (hours: number) => new Date(Date.now() - hours * HOUR).toISOString();

// 가상(시험 자료). 접수함의 sample-6(완료)과 이어지는 주문, 그리고 수정 메일로 두 번째 버전이 생긴 주문이다.
function seed(): Order[] {
  return [
    {
      id: "ord-6",
      orderNo: "ORD-샘플-0006",
      customerName: "가상식당",
      poNumber: "PO-2026-0511",
      versions: [
        {
          version: 1,
          state: "current",
          createdAt: ago(72),
          fromRequestId: "sample-6",
          items: [
            { productName: "양파", quantity: "2", unit: "박스(50kg)", unitPrice: "1,200" },
            { productName: "대파", quantity: "1", unit: "박스(10kg)", unitPrice: "2,500" },
          ],
        },
      ],
    },
    {
      id: "ord-5",
      orderNo: "ORD-샘플-0005",
      customerName: "가상수입식품",
      poNumber: null,
      versions: [
        { version: 1, state: "superseded", createdAt: ago(50), fromRequestId: "sample-4", items: [{ productName: "마늘", quantity: "80", unit: "kg", unitPrice: "7,400" }] },
        { version: 2, state: "current", createdAt: ago(26), fromRequestId: "sample-4-r2", items: [{ productName: "마늘", quantity: "100", unit: "kg", unitPrice: "7,400" }] },
      ],
    },
  ];
}

// shortcut: 서버 메모리 저장소다. 개별 접수함이라 본래는 내 접수 건의 주문만 읽어야 한다. DB 연결 때 사용자별 조회로 바꾼다.
const store = globalThis as unknown as { __orders?: Order[]; __orderSeq?: number };
export const getOrders = (): Order[] => (store.__orders ??= seed());
export const getOrder = (id: string): Order | undefined => getOrders().find((o) => o.id === id);

const toItem = (line: ReviewLine): OrderItemView => ({
  productName: line.productName.value ?? "",
  quantity: line.quantity.value ?? "",
  unit: line.unit.value ?? "",
  unitPrice: line.unitPrice.value,
});

// 승인된 접수 건으로 새 주문을 만든다. 주문 번호가 생겨야 요청이 완료된다(FR-022). 실제 등록은 흉내만 낸다.
export function createOrder(requestId: string, customerName: string, poNumber: string | null, lines: ReviewLine[]): string {
  store.__orderSeq = (store.__orderSeq ?? 0) + 1;
  const orderNo = `ORD-시험-${String(store.__orderSeq).padStart(4, "0")}`;
  const order: Order = {
    id: `ord-${orderNo}`,
    orderNo,
    customerName,
    poNumber,
    versions: [{ version: 1, state: "current", createdAt: new Date().toISOString(), fromRequestId: requestId, items: lines.map(toItem) }],
  };
  store.__orders = [order, ...getOrders()];
  return orderNo;
}

// 수정 메일은 원래 주문에 새 버전을 더한다. 새로 읽은 값만 덮고 나머지는 이전 값을 그대로 둔다.
export function reviseOrder(orderNo: string, requestId: string, lines: ReviewLine[]): string | null {
  const order = getOrders().find((o) => o.orderNo === orderNo);
  const current = order && currentVersion(order);
  if (!order || !current) return null;
  const items = current.items.map((prior) => {
    const line = lines.find((l) => l.productName.value === prior.productName);
    if (!line) return prior;
    const item = toItem(line);
    return { productName: prior.productName, quantity: item.quantity || prior.quantity, unit: item.unit || prior.unit, unitPrice: item.unitPrice ?? prior.unitPrice };
  });
  const updated = addVersion(order, items, { createdAt: new Date().toISOString(), fromRequestId: requestId });
  store.__orders = getOrders().map((o) => (o.id === order.id ? updated : o));
  return orderNo;
}
