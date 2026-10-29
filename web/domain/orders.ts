// 주문 목록·상세(S-10)의 규칙. 주문은 버전으로 쌓이고 바뀐 값은 지우지 않고 "대체됨"으로 남는다(FR-014).
export type OrderItemView = { productName: string; quantity: string; unit: string; unitPrice: string | null };

export type OrderVersion = {
  version: number;
  state: "current" | "superseded";
  createdAt: string;
  fromRequestId: string; // 이 버전을 만든 접수 건(수정 메일이면 원래 주문과 다른 접수 건)
  items: OrderItemView[];
};

export type Order = {
  id: string;
  orderNo: string;
  customerName: string;
  poNumber: string | null;
  versions: OrderVersion[];
};

export const currentVersion = (order: Order): OrderVersion | undefined => order.versions.find((v) => v.state === "current");

export type VersionChange = { productName: string; field: "quantity" | "unit" | "unitPrice"; before: string | null; after: string | null };

// 앞 버전과 비교해 값이 달라진 칸, 새로 생긴 품목, 빠진 품목을 모은다. 빠진 품목도 이전 버전에는 그대로 남아 있다.
export function diffVersions(before: readonly OrderItemView[], after: readonly OrderItemView[]): VersionChange[] {
  const changes: VersionChange[] = [];
  for (const item of after) {
    const prior = before.find((b) => b.productName === item.productName);
    if (!prior) {
      changes.push({ productName: item.productName, field: "quantity", before: null, after: item.quantity });
      continue;
    }
    for (const field of ["quantity", "unit", "unitPrice"] as const) {
      if (prior[field] !== item[field]) changes.push({ productName: item.productName, field, before: prior[field], after: item[field] });
    }
  }
  for (const prior of before) {
    if (!after.some((a) => a.productName === prior.productName)) {
      changes.push({ productName: prior.productName, field: "quantity", before: prior.quantity, after: null });
    }
  }
  return changes;
}

// 엑셀·CSV 내보내기(B-03): 현재 버전의 품목을 한 줄씩 내보낸다. 엑셀에서 한글이 깨지지 않게 앞에 BOM을 붙인다.
// 값은 외부 거래처 메일에서 읽어 온 것이라, =, +, -, @, 탭, 줄바꿈으로 시작하면 엑셀이 수식으로 실행할 수 있다(CSV 수식 주입).
// 그런 값 앞에 '를 붙여 글자로만 보이게 한다. 단가의 음수(-1,200 같은 숫자 모양)만 그대로 둔다.
const FORMULA_START = /^[=+\-@\t\r]/;
const PLAIN_NEGATIVE_NUMBER = /^-[\d,]+(\.\d+)?$/;
export const safeCsvText = (text: string) => (FORMULA_START.test(text) && !PLAIN_NEGATIVE_NUMBER.test(text) ? `'${text}` : text);
const csvCell = (value: string | null) => `"${safeCsvText(value ?? "").replace(/"/g, '""')}"`;
export function ordersToCsv(orders: readonly Order[], truncatedNote: string | null = null): string {
  const header = ["주문 번호", "거래처", "발주번호", "현재 버전", "품목", "수량", "단위", "단가"];
  const lines = orders.flatMap((order) => {
    const current = currentVersion(order);
    return (current?.items ?? []).map((item) =>
      [order.orderNo, order.customerName, order.poNumber, String(current?.version), item.productName, item.quantity, item.unit, item.unitPrice].map(csvCell).join(","),
    );
  });
  const note = truncatedNote ? [csvCell(truncatedNote)] : []; // 잘렸을 때만 맨 아래에 한 줄 알려 준다
  return `﻿${[header.map(csvCell).join(","), ...lines, ...note].join("\r\n")}\r\n`;
}

// 새 버전을 더한다. 이전 유효 버전은 지우지 않고 "대체됨"으로 바꾼다.
export function addVersion(order: Order, items: OrderItemView[], meta: { createdAt: string; fromRequestId: string }): Order {
  const next = Math.max(0, ...order.versions.map((v) => v.version)) + 1;
  return {
    ...order,
    versions: [
      ...order.versions.map((v) => (v.state === "current" ? { ...v, state: "superseded" as const } : v)),
      { version: next, state: "current", items, ...meta },
    ],
  };
}

// 주문 목록: 최근 등록 순으로 늘어놓고, 검색어가 있으면 주문번호·거래처·발주번호·품목에서 찾는다.
export function listOrders(orders: readonly Order[], query = ""): Order[] {
  const q = query.trim().toLowerCase();
  const text = (o: Order) =>
    [o.orderNo, o.customerName, o.poNumber ?? "", ...(currentVersion(o)?.items.map((i) => i.productName) ?? [])].join(" ").toLowerCase();
  const latest = (o: Order) => currentVersion(o)?.createdAt ?? "";
  return orders.filter((o) => !q || text(o).includes(q)).sort((a, b) => latest(b).localeCompare(latest(a)));
}
