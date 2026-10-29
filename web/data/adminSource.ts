import type { Role } from "../domain/access";
import { toAdminEvents, toMembers, toSummary, type AdminEvent, type DbAdminEvent, type DbProfileRow, type DbSummaryRow, type Summary } from "../domain/adminFromDb";
import { wouldRemoveLastAdmin, type Member } from "../domain/members";
import { createSupabaseServer } from "../infra/supabase";

export const EVENT_LIMIT = 100;
export type AdminPart = "집계" | "회원 목록" | "요청 기록";
// 못 읽은 부분은 0건이나 빈 목록으로 꾸미지 않고 failed에 이름을 담아 화면이 "읽지 못했어요"로 알린다.
export type AdminLoad = { summary: Summary | null; members: Member[]; events: AdminEvent[]; failed: AdminPart[] };

// 관리자 화면 읽기. 로그인한 관리자의 권한(RLS)으로 읽는다: 집계 뷰는 전체 접수 건을 세고, 회원은 전체를 읽고, 요청 기록은 상태 변화만 읽는다.
// 메일 제목·본문·발송 메일은 읽지 않는다(관리자의 열람 범위가 정해지기 전, ERD-rules 9-2).
export async function loadAdmin(): Promise<AdminLoad> {
  const supabase = (await createSupabaseServer())!;
  const [summary, profiles, events] = await Promise.all([
    supabase.from("admin_request_summary").select("*").maybeSingle(),
    supabase.from("profiles").select("id,email,name,role,created_at").order("created_at").limit(200),
    supabase.from("request_events").select("request_id,created_at,from_status,to_status,actor_role,reason").order("created_at", { ascending: false }).limit(EVENT_LIMIT),
  ]);
  const failed: AdminPart[] = [];
  if (summary.error || !summary.data) failed.push("집계");
  if (profiles.error) failed.push("회원 목록");
  if (events.error) failed.push("요청 기록");
  return {
    summary: toSummary((summary.data ?? null) as DbSummaryRow | null),
    members: toMembers((profiles.data ?? []) as DbProfileRow[]),
    events: toAdminEvents((events.data ?? []) as DbAdminEvent[]),
    failed,
  };
}

export type RoleResult = "changed" | "error" | "missing" | "failed";

// 역할 변경. DB에는 "마지막 관리자는 낮출 수 없다"는 규칙이 없어서 같은 규칙(domain/members의 wouldRemoveLastAdmin)을 바꾸기 전에 코드에서 지킨다.
// 관리자 수는 회원 목록(200명까지)에서 세지 않고 따로 센다. 바꾸는 권한은 DB(profiles_admin_update)가 다시 확인하고, 바뀐 줄이 없으면 실패로 본다.
export async function changeRoleInDb(id: string, role: Role): Promise<RoleResult> {
  const supabase = (await createSupabaseServer())!;
  const target = await supabase.from("profiles").select("id,role").eq("id", id).maybeSingle();
  if (target.error) return "failed";
  if (!target.data) return "missing";
  if (target.data.role === "admin" && role !== "admin") {
    const admins = await supabase.from("profiles").select("id", { count: "exact", head: true }).eq("role", "admin");
    if (admins.error || admins.count === null) return "failed";
    if (wouldRemoveLastAdmin("admin", role, admins.count)) return "error";
  }
  const updated = await supabase.from("profiles").update({ role }).eq("id", id).select("id");
  return updated.error || updated.data?.length !== 1 ? "failed" : "changed";
}
