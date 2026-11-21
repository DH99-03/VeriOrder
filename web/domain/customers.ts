// 거래처의 연락 정보(ERD 4-6 customers·customer_senders). 전화번호는 DB 설계에 없어서 두지 않는다.
export type CustomerInfo = { name: string; senderAddresses: string[]; deliveryAddress: string; orderFormat: string; currency: string };

export type DbCustomerRow = {
  name: string;
  currency: string;
  delivery_address: string | null;
  order_format: string | null;
  customer_senders: { address: string }[] | null;
};

// Gmail로 처음 들어와 자동 등록된 거래처는 배송지와 주문 형식이 비어 있다. 빈 줄 대신 비어 있다는 사실을 보인다.
export function customerFromDb(row: DbCustomerRow): CustomerInfo {
  return {
    name: row.name,
    senderAddresses: (row.customer_senders ?? []).map((sender) => sender.address),
    deliveryAddress: row.delivery_address?.trim() || "배송지 미입력",
    orderFormat: row.order_format?.trim() || "주문 형식 미입력",
    currency: row.currency,
  };
}

export type CustomerLookup = (name: string | null) => CustomerInfo | null;

export function lookupByName(customers: readonly CustomerInfo[]): CustomerLookup {
  const byName = new Map(customers.map((customer) => [customer.name, customer]));
  return (name) => (name === null ? null : (byName.get(name) ?? null));
}
