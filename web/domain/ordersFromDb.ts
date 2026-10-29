import type { Order, OrderItemView, OrderVersion } from "./orders.ts";

// DB 행(주문 → 버전 → 품목, 거래처·상품 이름 포함) → 주문 화면 모양(Order). 화면은 Order만 알고 DB 모양을 모른다.
export type DbOrderRow = {
  id: string;
  order_no: string;
  po_number: string | null;
  customers: { name: string } | null;
  order_versions:
    | {
        version: number;
        state: "current" | "superseded";
        created_at: string;
        from_request_id: string;
        order_items:
          | { line_no: number; quantity: number | string; unit: string; unit_price: number | string | null; products: { name: string } | null }[]
          | null;
      }[]
    | null;
};

// 수량·단가는 DB의 numeric이라 숫자나 문자열로 온다. 계산하지 않고 보이는 모양만 정한다(단가는 천 단위 쉼표, 수량은 불필요한 0 없이).
const quantityText = (value: number | string): string => String(Number(value));
const priceText = (value: number | string | null): string | null => (value === null ? null : Number(value).toLocaleString("ko-KR", { maximumFractionDigits: 4 }));

export function toOrder(row: DbOrderRow): Order {
  const versions: OrderVersion[] = [...(row.order_versions ?? [])]
    .sort((a, b) => a.version - b.version)
    .map((v) => ({
      version: v.version,
      state: v.state,
      createdAt: v.created_at,
      fromRequestId: v.from_request_id,
      items: [...(v.order_items ?? [])]
        .sort((a, b) => a.line_no - b.line_no)
        .map((i): OrderItemView => ({ productName: i.products?.name ?? "(상품 없음)", quantity: quantityText(i.quantity), unit: i.unit, unitPrice: priceText(i.unit_price) })),
    }));
  return { id: row.id, orderNo: row.order_no, customerName: row.customers?.name ?? "(거래처 없음)", poNumber: row.po_number, versions };
}

export const toOrders = (rows: readonly DbOrderRow[]): Order[] => rows.map(toOrder);

// 한 번에 읽는 건수(limit)보다 전체가 많으면 어디까지 보이는지 알려 준다(목록 화면과 내보내기 파일 맨 아래).
export function ordersTruncationNotice(total: number | null, shown: number): string | null {
  return total !== null && total > shown ? `최근 ${shown}건만 보여요(전체 ${total}건). 오래된 주문은 아직 이 화면에서 열 수 없어요.` : null;
}
