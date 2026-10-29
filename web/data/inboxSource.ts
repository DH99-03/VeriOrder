import { cache } from "react";
import type { InboxItem } from "../domain/inbox";
import { toInboxItems, type DbInboxRow, type SenderMap } from "../domain/inboxFromDb";
import { createSupabaseServer } from "../infra/supabase";
import { getInboxItems } from "./mockInbox";

export type InboxLoad = { items: InboxItem[]; testData: boolean; error: string | null; truncatedTotal: number | null };

export const LIMIT = 200;
const SELECT = "id,status,ai_stage,created_at,mail_messages(message_id,source,from_address,subject,body_text,mail_attachments(filename)),extractions(status,created_at,raw_json)";

// 접수함 읽기. 로그인한 사용자의 권한(RLS)으로 읽으므로 본인이 접수한 건만 돌아온다(코드에서 소유자를 따로 거르지 않는다).
// 가짜 자료(시험 자료)는 DB를 쓸 수 없을 때만 쓴다: 환경변수 TEST_DATA_MODE=1, Supabase 설정이 없음, 개발용 가짜 로그인.
// 같은 요청 안에서 여러 곳(레이아웃·페이지)이 불러도 한 번만 묻도록 cache로 감싼다.
// 실제 DB를 쓸 수 있는지: TEST_DATA_MODE가 꺼져 있고, Supabase 설정이 있고, Supabase로 로그인한 상태(개발용 가짜 로그인이 아님).
export const inboxMode = cache(async (): Promise<"db" | "mock"> => {
  if (process.env.TEST_DATA_MODE === "1") return "mock";
  const supabase = await createSupabaseServer();
  if (!supabase) return "mock";
  const { data } = await supabase.auth.getUser();
  return data.user ? "db" : "mock";
});

export const loadInbox = cache(async (): Promise<InboxLoad> => {
  if ((await inboxMode()) === "mock") return { items: getInboxItems(), testData: true, error: null, truncatedTotal: null };
  const supabase = (await createSupabaseServer())!;

  const [requests, senders] = await Promise.all([
    supabase.from("requests").select(SELECT, { count: "exact" }).order("created_at", { ascending: false }).limit(LIMIT),
    supabase.from("customer_senders").select("address, customers(name)"),
  ]);
  // 거래처 조회가 실패하면 모든 카드가 "거래처 미식별"로 보여 담당자가 잘못 고를 수 있으므로 일부만 보이지 않고 오류로 알린다.
  if (requests.error || senders.error) {
    return { items: [], testData: false, error: "접수 목록을 불러오지 못했어요. 잠시 뒤 다시 열어 보세요. 계속되면 관리자에게 알려 주세요.", truncatedTotal: null };
  }
  const names: SenderMap = new Map(
    ((senders.data ?? []) as unknown as { address: string; customers: { name: string } | null }[])
      .filter((s) => s.customers?.name)
      .map((s) => [s.address.trim().toLowerCase(), s.customers!.name]),
  );
  const total = requests.count ?? null;
  return { items: toInboxItems((requests.data ?? []) as unknown as DbInboxRow[], names), testData: false, error: null, truncatedTotal: total !== null && total > LIMIT ? total : null };
});
