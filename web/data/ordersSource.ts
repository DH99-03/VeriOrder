import { cache } from "react";
import type { Order } from "../domain/orders";
import { toOrder, toOrders, type DbOrderRow } from "../domain/ordersFromDb";
import { toHistory, type DbEvent, type HistoryEntry } from "../domain/reviewFromDb";
import { createSupabaseServer } from "../infra/supabase";
import { inboxMode } from "./inboxSource";
import { getInboxItems } from "./mockInbox";
import { getOrder, getOrders } from "./mockOrders";
import { getHistory } from "./mockReview";

export type OrdersLoad = { orders: Order[]; testData: boolean; error: string | null; truncatedTotal: number | null };
export type OrderRequest = { requestId: string; exists: boolean; history: HistoryEntry[] };

export const LIMIT = 200;
const SELECT =
  "id,order_no,po_number,customers(name),order_versions(version,state,created_at,from_request_id,order_items(line_no,quantity,unit,unit_price,products(name)))";
const LOAD_ERROR = "주문 목록을 불러오지 못했어요. 잠시 뒤 다시 열어 보세요. 계속되면 관리자에게 알려 주세요.";

// 주문 읽기. 로그인한 사용자 권한(행 단위 권한)으로 읽으므로 내가 접수한 건의 주문만 돌아온다(코드에서 소유자를 따로 거르지 않는다).
// 가짜 자료는 DB를 쓸 수 없을 때(시험 자료 모드)만 쓴다. 같은 요청 안에서 여러 곳이 불러도 한 번만 묻는다.
export const loadOrders = cache(async (): Promise<OrdersLoad> => {
  if ((await inboxMode()) === "mock") return { orders: getOrders(), testData: true, error: null, truncatedTotal: null };
  const supabase = (await createSupabaseServer())!;
  // 주문 번호는 발급 순서대로 늘어나는 번호(SO-000001)라 내림차순이 최근 주문이다. 정렬이 없으면 200건이 넘을 때 어떤 건이 올지 정해지지 않는다.
  const { data, error, count } = await supabase.from("orders").select(SELECT, { count: "exact" }).order("order_no", { ascending: false }).limit(LIMIT);
  if (error) return { orders: [], testData: false, error: LOAD_ERROR, truncatedTotal: null };
  return { orders: toOrders((data ?? []) as unknown as DbOrderRow[]), testData: false, error: null, truncatedTotal: count !== null && count > LIMIT ? count : null };
});

// 건수만 필요한 곳(홈)용. 주문·버전·품목을 모두 읽지 않고 개수만 센다. 읽기 오류는 null이다.
export async function countOrders(): Promise<{ count: number | null; testData: boolean }> {
  if ((await inboxMode()) === "mock") return { count: getOrders().length, testData: true };
  const supabase = (await createSupabaseServer())!;
  const { count, error } = await supabase.from("orders").select("id", { count: "exact", head: true });
  return { count: error ? null : (count ?? 0), testData: false };
}

// 주문 한 건. 없는 id, 남의 주문, 형식이 틀린 id는 모두 null이라 화면이 같은 404를 보인다.
export async function loadOrder(id: string): Promise<{ order: Order; testData: boolean } | null> {
  if ((await inboxMode()) === "mock") {
    const order = getOrder(id);
    return order ? { order, testData: true } : null;
  }
  const supabase = (await createSupabaseServer())!;
  const { data, error } = await supabase.from("orders").select(SELECT).eq("id", id).maybeSingle();
  if (error || !data) return null;
  return { order: toOrder(data as unknown as DbOrderRow), testData: false };
}

// 주문의 각 버전을 만든 접수 건과 그 처리 기록. 내가 볼 수 없는 접수 건은 exists가 false다.
export async function loadOrderRequests(order: Order): Promise<OrderRequest[]> {
  const ids = [...new Set(order.versions.map((v) => v.fromRequestId))];
  if ((await inboxMode()) === "mock") {
    const inbox = getInboxItems();
    return order.versions.map((v) => {
      const exists = inbox.some((i) => i.id === v.fromRequestId);
      return { requestId: v.fromRequestId, exists, history: exists ? getHistory(v.fromRequestId) : [] };
    });
  }
  const supabase = (await createSupabaseServer())!;
  const [requests, events] = await Promise.all([
    supabase.from("requests").select("id").in("id", ids),
    supabase.from("request_events").select("request_id,created_at,from_status,to_status,actor_role,reason").in("request_id", ids),
  ]);
  const visible = new Set(((requests.data ?? []) as { id: string }[]).map((r) => r.id));
  const byRequest = new Map<string, DbEvent[]>();
  for (const e of (events.data ?? []) as (DbEvent & { request_id: string })[]) byRequest.set(e.request_id, [...(byRequest.get(e.request_id) ?? []), e]);
  return order.versions.map((v) => ({ requestId: v.fromRequestId, exists: visible.has(v.fromRequestId), history: toHistory(byRequest.get(v.fromRequestId) ?? []) }));
}
