// 가상(시험 자료). fixtures/catalog/customers.json의 거래처 3곳과 같은 값이다(ERD 4-6 customers·customer_senders).
// 전화번호는 DB 설계에 없어서 두지 않는다. 상호·주소·발신 주소는 모두 지어낸 것이고 발신 주소는 .example 도메인이다.
export type CustomerInfo = { name: string; senderAddresses: string[]; deliveryAddress: string; orderFormat: string; currency: string };

const CUSTOMERS: CustomerInfo[] = [
  { name: "가상식당", senderAddresses: ["order@gasang-sikdang.example"], deliveryAddress: "가상시 가상구 샘플로 1", orderFormat: "본문 텍스트", currency: "KRW" },
  { name: "가상급식센터", senderAddresses: ["purchase@gasang-cafeteria.example"], deliveryAddress: "가상시 샘플구 급식로 22", orderFormat: "엑셀 첨부(xlsx)", currency: "KRW" },
  { name: "가상수입식품", senderAddresses: ["buy@gasang-import.example"], deliveryAddress: "가상시 항만구 물류로 303", orderFormat: "PDF 첨부(텍스트형)", currency: "USD" },
];

export const getCustomerInfo = (name: string | null): CustomerInfo | null => CUSTOMERS.find((c) => c.name === name) ?? null;
