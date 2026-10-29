import { parseRole } from "./access.ts";
import type { Member } from "./members.ts";
import type { RequestStatus } from "./requestLabels.ts";
import { toHistory, type DbEvent, type HistoryEntry } from "./reviewFromDb.ts";

// 관리자 화면(S-08)이 DB에서 읽은 행 → 화면 모양. 화면은 이 모양만 알고 DB 모양을 모른다.
// 집계 뷰(admin_request_summary)는 분모(total)와 상태별 숫자를 한 줄로 준다.
export type DbSummaryRow = { total: number; requested: number; approved: number; rejected: number; processing: number; done: number; other: number; today: number };
export type Summary = { total: number; byStatus: Record<RequestStatus, number>; today: number; mismatch: boolean };

const STATUSES: readonly RequestStatus[] = ["requested", "approved", "rejected", "processing", "done"];

// 상태별 숫자와 기타를 더한 값이 분모와 다르면 mismatch로 알린다(손으로 센 값과 맞는지 확인하는 규칙, NFR-004).
export function toSummary(row: DbSummaryRow | null): Summary | null {
  if (!row) return null;
  const byStatus = Object.fromEntries(STATUSES.map((s) => [s, row[s]])) as Record<RequestStatus, number>;
  const sum = STATUSES.reduce((n, s) => n + row[s], 0) + row.other;
  return { total: row.total, byStatus, today: row.today, mismatch: sum !== row.total };
}

export type DbProfileRow = { id: string; email: string; name: string | null; role: string; created_at: string };

// 알 수 없는 역할의 행은 화면에서 잘못 바꾸지 않도록 건너뛴다. 이름이 없으면 이메일을 이름 자리에 쓴다.
export function toMembers(rows: readonly DbProfileRow[]): Member[] {
  return rows.flatMap((r) => {
    const role = parseRole(r.role);
    return role ? [{ id: r.id, name: r.name?.trim() || r.email, email: r.email, role, joinedAt: r.created_at }] : [];
  });
}

export type DbAdminEvent = DbEvent & { request_id: string };
export type AdminEvent = HistoryEntry & { requestId: string };

// 요청 기록은 최근 것이 위로. 긴 요청 번호는 앞 8자만 보인다(상태 변화만 보이고 메일 내용은 보이지 않는다).
export function toAdminEvents(rows: readonly DbAdminEvent[]): AdminEvent[] {
  return rows
    .map((r) => ({ ...toHistory([r])[0], requestId: r.request_id.slice(0, 8) }))
    .sort((a, b) => b.at.localeCompare(a.at));
}
