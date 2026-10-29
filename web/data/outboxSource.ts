import { toOutboundMails, type DbOutboundRow } from "../domain/outboundFromDb";
import type { OutboundMail } from "../domain/outbound";
import { createSupabaseServer } from "../infra/supabase";
import { loadInbox } from "./inboxSource";

export type OutboxLoad = { mails: OutboundMail[]; customers: Record<string, string | null>; error: string | null };

const SELECT = "id,request_id,to_address,subject,body,created_by,status,created_at,approved_at,sent_at,failure_reason";
const LOAD_ERROR = "보낼 메일을 불러오지 못했어요. 새로고침해도 같으면 관리자에게 알려 주세요.";

// 실제 DB의 보낼 메일. 로그인한 사용자의 권한(RLS)으로 읽어 본인 접수 건의 메일만 돌아온다(코드에서 따로 거르지 않는다).
// 거래처 이름은 접수함이 이미 거래처를 찾아 둔 결과를 쓴다(접수 건 id → 거래처).
export async function loadOutbox(): Promise<OutboxLoad> {
  const supabase = (await createSupabaseServer())!;
  const [mails, inbox] = await Promise.all([supabase.from("outbound_mails").select(SELECT).order("created_at", { ascending: false }), loadInbox()]);
  if (mails.error) return { mails: [], customers: {}, error: LOAD_ERROR };
  return {
    mails: toOutboundMails((mails.data ?? []) as unknown as DbOutboundRow[]),
    customers: Object.fromEntries(inbox.items.map((item) => [item.id, item.customerName])),
    error: null,
  };
}
