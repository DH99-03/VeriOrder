import { SAMPLE_LIMIT, SAMPLE_SUBJECT } from "../domain/sampleOrderMail";
import { createSupabaseServer } from "../infra/supabase";

// 이 계정이 최근(제한 창 안에) 만든 샘플 주문의 접수 시각. 로그인한 사용자의 권한(RLS)으로 읽어 본인 것만 센다.
// 읽지 못하면 null: 부르는 쪽이 샘플을 만들지 않는다(제한을 확인하지 못한 채 AI 한도를 쓰지 않게).
export async function recentSampleTimes(now: Date): Promise<Date[] | null> {
  const supabase = await createSupabaseServer();
  if (!supabase) return null;
  const since = new Date(now.getTime() - SAMPLE_LIMIT.windowMinutes * 60_000).toISOString();
  const { data, error } = await supabase
    .from("requests")
    .select("created_at, mail_messages!inner(subject)")
    .eq("mail_messages.subject", SAMPLE_SUBJECT)
    .gte("created_at", since)
    .limit(SAMPLE_LIMIT.max);
  if (error) return null;
  return ((data ?? []) as { created_at: string }[]).map((row) => new Date(row.created_at));
}
