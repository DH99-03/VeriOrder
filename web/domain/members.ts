import type { Role } from "./access";

// 회원·역할 관리(S-08). 역할은 관리자만 바꾸고(FR-026), 마지막 관리자는 낮출 수 없다.
export type Member = { id: string; name: string; email: string; role: Role; joinedAt: string };

export type RoleChange = { members: Member[]; error: string | null };

export const MEMBER_NOT_FOUND = "회원을 찾을 수 없습니다";
export const LAST_ADMIN = "마지막 관리자는 다른 역할로 바꿀 수 없습니다";

// 지금 관리자가 한 명뿐인데 그 사람을 관리자가 아닌 역할로 바꾸려는가. 실제 DB는 회원을 일부만 읽어 세지 않고 관리자 수를 따로 센다.
export const wouldRemoveLastAdmin = (currentRole: Role, nextRole: Role, adminCount: number) => currentRole === "admin" && nextRole !== "admin" && adminCount <= 1;

export function changeRole(members: readonly Member[], id: string, role: Role): RoleChange {
  const target = members.find((m) => m.id === id);
  if (!target) return { members: [...members], error: MEMBER_NOT_FOUND };
  if (wouldRemoveLastAdmin(target.role, role, members.filter((m) => m.role === "admin").length)) return { members: [...members], error: LAST_ADMIN };
  return { members: members.map((m) => (m.id === id ? { ...m, role } : m)), error: null };
}

// 집계 숫자는 분모를 함께 보여 주고 손으로 센 값과 맞춘다(NFR-004).
export function countBy<T>(items: readonly T[], key: (item: T) => string) {
  const counts: Record<string, number> = {};
  for (const item of items) counts[key(item)] = (counts[key(item)] ?? 0) + 1;
  return counts;
}
