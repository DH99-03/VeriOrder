import { cache } from "react";
import { customerFromDb, lookupByName, type CustomerLookup, type DbCustomerRow } from "../domain/customers";
import { createSupabaseServer } from "../infra/supabase";
import { inboxMode } from "./inboxSource";
import { getCustomerInfo } from "./mockCustomers";

const NOT_FOUND: CustomerLookup = () => null;

// 거래처 연락 정보를 이름으로 찾는 함수. 가짜 자료는 접수함과 같은 조건(시험 자료 모드)에서만 쓴다.
// 연락 정보는 목록 옆에 덧붙는 참고 값이라, 읽지 못하면 목록은 그대로 보이고 연락 정보만 비운다(원인은 서버 로그에 남긴다).
export const loadCustomerLookup = cache(async (): Promise<CustomerLookup> => {
  if ((await inboxMode()) === "mock") return getCustomerInfo;
  const supabase = (await createSupabaseServer())!;
  const { data, error } = await supabase.from("customers").select("name,currency,delivery_address,order_format,customer_senders(address)");
  if (error) {
    console.error(`거래처 연락 정보를 읽지 못했습니다(코드 ${error.code}).`);
    return NOT_FOUND;
  }
  return lookupByName(((data ?? []) as unknown as DbCustomerRow[]).map(customerFromDb));
});
