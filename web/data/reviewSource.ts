import type { InboxItem } from "../domain/inbox";
import { senderKey, toInboxItem, type DbInboxRow } from "../domain/inboxFromDb";
import type { ReviewDetail } from "../domain/review";
import { toHistory, toReviewDetail, type DbEvent, type HistoryEntry } from "../domain/reviewFromDb";
import type { CatalogProduct } from "../domain/registerBody";
import { createSupabaseServer } from "../infra/supabase";
import { unitsByName } from "./agreementSource";
import { getHistory, getReview } from "./mockReview";
import { getInboxItems } from "./mockInbox";
import { inboxMode } from "./inboxSource";

export type Customer = { id: string; name: string; currency: string | null };
export type ReviewLoad = { item: InboxItem; detail: ReviewDetail | null; history: HistoryEntry[]; customers: Customer[]; customerId: string | null; mailMessageId: string | null; unitsByProduct: Record<string, string[]> | undefined; testData: boolean };

const SELECT =
  "id,status,ai_stage,created_at,mail_message_id,mail_messages(message_id,source,from_address,subject,body_text,mail_attachments(filename)),extractions(status,created_at,raw_json)";

// 회사 설정의 거래처 목록과 발신 주소 → 거래처. 승인할 때 거래처 id가 필요하다.
export async function loadCustomers() {
  const supabase = await createSupabaseServer();
  if (!supabase) return { customers: [] as Customer[], bySender: new Map<string, Customer>() };
  const [customers, senders] = await Promise.all([
    supabase.from("customers").select("id,name,currency").order("name"),
    supabase.from("customer_senders").select("address,customer_id"),
  ]);
  const list = (customers.data ?? []) as Customer[];
  const byId = new Map(list.map((c) => [c.id, c]));
  const bySender = new Map<string, Customer>();
  for (const s of (senders.data ?? []) as { address: string; customer_id: string }[]) {
    const c = byId.get(s.customer_id);
    if (c) bySender.set(s.address.trim().toLowerCase(), c);
  }
  return { customers: list, bySender };
}

// 승인할 때 품목을 상품 목록과 맞추기 위한 이름·별칭 목록.
export async function loadCatalog(): Promise<CatalogProduct[] | null> {
  const supabase = await createSupabaseServer();
  if (!supabase) return null;
  const { data, error } = await supabase.from("products").select("id,name,product_aliases(alias),product_units(unit)");
  if (error) return null; // 읽기 오류는 빈 목록이 아니라 실패로 알린다
  return ((data ?? []) as unknown as { id: string; name: string; product_aliases: { alias: string }[] | null; product_units: { unit: string }[] | null }[]).map((p) => ({
    id: p.id,
    name: p.name,
    aliases: (p.product_aliases ?? []).map((a) => a.alias),
    units: (p.product_units ?? []).map((u) => u.unit),
  }));
}

// 확인 화면 한 건 읽기. 로그인한 사용자의 권한(RLS)으로 읽으므로 남의 접수 건은 돌아오지 않는다(null → 화면은 404).
// 가짜 자료는 DB를 쓸 수 없을 때(시험 자료 모드)만 쓴다.
export async function loadReview(id: string): Promise<ReviewLoad | null> {
  if ((await inboxMode()) === "mock") {
    const item = getInboxItems().find((i) => i.id === id);
    return item ? { item, detail: getReview(id), history: getHistory(id), customers: [], customerId: null, mailMessageId: null, unitsByProduct: undefined, testData: true } : null;
  }
  const supabase = (await createSupabaseServer())!;
  const { data, error } = await supabase.from("requests").select(SELECT).eq("id", id).maybeSingle();
  if (error || !data) return null; // 없는 건, 남의 건, 형식이 틀린 id 모두 같은 404
  const row = data as unknown as DbInboxRow & { mail_message_id: string | null; mail_messages: { body_text: string | null; from_address: string } | null };
  const mail = row.mail_messages;
  if (!mail) return null;

  const [{ customers, bySender }, catalog, events] = await Promise.all([
    loadCustomers(),
    loadCatalog(),
    supabase.from("request_events").select("created_at,from_status,to_status,actor_role,reason").eq("request_id", id),
  ]);
  const customer = bySender.get(senderKey(mail.from_address)) ?? null;
  const item = toInboxItem(row, new Map(customer ? [[senderKey(mail.from_address), customer.name]] : []));
  if (!item) return null;
  const ok = (row.extractions ?? []).filter((e) => e.status === "ok").sort((a, b) => a.created_at.localeCompare(b.created_at));
  const detail = toReviewDetail({
    id,
    senderAddress: mail.from_address,
    bodyText: mail.body_text ?? "",
    customerName: customer?.name ?? null,
    rawJson: ok.at(-1)?.raw_json ?? null,
  });
  return { item, detail, history: toHistory((events.data ?? []) as DbEvent[]), customers, customerId: customer?.id ?? null, mailMessageId: row.mail_message_id, unitsByProduct: unitsByName(catalog ?? []), testData: false };
}
