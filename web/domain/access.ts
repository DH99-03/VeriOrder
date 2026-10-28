// 역할과 화면 접근 규칙. 화면·서버가 같은 표를 쓰도록 여기 한 곳에만 둔다(IA 4장, spec 3-6).
export const ROLES = ["general", "admin", "executive"] as const;
export type Role = (typeof ROLES)[number];

export const ROLE_LABEL: Record<Role, string> = {
  general: "일반(영업지원팀)",
  admin: "관리자(서비스 개발자)",
  executive: "경영(읽기 전용)",
};

export type MenuItem = { path: string; label: string; screen: string; roles: readonly Role[] };

// shortcut: 관리자의 "점검용 읽기"는 개별 접수함·열람 범위가 정해질 때까지 열지 않는다(IA 10장).
export const MENU: readonly MenuItem[] = [
  { path: "/inbox", label: "접수함", screen: "S-02", roles: ["general"] },
  { path: "/approvals", label: "승인 대기함", screen: "S-05", roles: ["general"] },
  { path: "/orders", label: "주문", screen: "S-10", roles: ["general"] },
  { path: "/analysis", label: "분석", screen: "S-09", roles: ["general", "executive"] },
  { path: "/settings", label: "회사 설정", screen: "S-07", roles: ["general"] },
  { path: "/admin", label: "관리자", screen: "S-08", roles: ["admin"] },
];

const FIRST_SCREEN: Record<Role, string> = { general: "/inbox", admin: "/admin", executive: "/analysis" };

export const firstScreen = (role: Role) => FIRST_SCREEN[role];

export const menuFor = (role: Role) => MENU.filter((item) => item.roles.includes(role));

// 하위 주소(/inbox/123)는 상위 메뉴와 같은 권한을 따른다. 목록에 없는 주소는 막는다.
export function canOpen(role: Role, pathname: string): boolean {
  const item = MENU.find((m) => pathname === m.path || pathname.startsWith(`${m.path}/`));
  return item !== undefined && item.roles.includes(role);
}

// 쿠키·폼처럼 밖에서 온 값은 여기서 걸러 쓴다.
export function parseRole(value: unknown): Role | null {
  return ROLES.find((role) => role === value) ?? null;
}

// 로그인 뒤 돌아갈 주소. 같은 사이트의 경로만 허용한다("//evil.example", "https://…" 같은 값은 기본값으로).
export function safeNext(value: unknown, fallback = "/"): string {
  return typeof value === "string" && value.startsWith("/") && !value.startsWith("//") && !value.includes("\\") ? value : fallback;
}
