import { toConnectionViews, type ConnectionView, type DbConnection } from "../domain/mailConnect";
import { createSupabaseServer } from "../infra/supabase";
import { inboxMode } from "./inboxSource";

export type MailConnectionsLoad = { mode: "db" | "mock"; connections: ConnectionView[]; error: string | null };

// 내 Gmail 연결. 로그인한 사용자 권한(행 단위 권한)으로 읽으므로 내 연결만 오고, 암호화된 열쇠는 읽을 수 없는 표라서 열람할 수도 없다.
// 개발용 가짜 로그인이나 시험 자료 모드에서는 읽을 DB 사용자가 없어 연결이 없는 것으로 본다(화면이 안내한다).
export async function loadMailConnections(): Promise<MailConnectionsLoad> {
  if ((await inboxMode()) === "mock") return { mode: "mock", connections: [], error: null };
  const supabase = (await createSupabaseServer())!;
  const { data, error } = await supabase.from("mail_connections").select("id,account_email,status,connected_at,last_checked_at").order("connected_at", { ascending: false });
  if (error) return { mode: "db", connections: [], error: "연결 상태를 불러오지 못했어요. 잠시 뒤 다시 열어 보세요. 계속되면 관리자에게 알려 주세요." };
  return { mode: "db", connections: toConnectionViews((data ?? []) as DbConnection[]), error: null };
}
