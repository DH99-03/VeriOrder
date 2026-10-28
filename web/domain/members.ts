import type { Role } from "./access";

// 회원·역할 관리(S-08). 역할은 관리자만 바꾸고(FR-026), 마지막 관리자는 낮출 수 없다.
export type Member = { id: string; name: string; email: string; role: Role; joinedAt: string };

export type RoleChange = { members: Member[]; error: string | null };

export function changeRole(members: readonly Member[], id: string, role: Role): RoleChange {
  const target = members.find((m) => m.id === id);
  if (!target) return { members: [...members], error: "회원을 찾을 수 없습니다" };
  const adminCount = members.filter((m) => m.role === "admin").length;
  if (target.role === "admin" && role !== "admin" && adminCount === 1) {
    return { members: [...members], error: "마지막 관리자는 다른 역할로 바꿀 수 없습니다" };
  }
  return { members: members.map((m) => (m.id === id ? { ...m, role } : m)), error: null };
}

// 집계 숫자는 분모를 함께 보여 주고 손으로 센 값과 맞춘다(NFR-004).
export function countBy<T>(items: readonly T[], key: (item: T) => string) {
  const counts: Record<string, number> = {};
  for (const item of items) counts[key(item)] = (counts[key(item)] ?? 0) + 1;
  return counts;
}
