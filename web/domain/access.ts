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
  { path: "/approvals", label: "보낼 메일함", screen: "S-05", roles: ["general"] },
  { path: "/orders", label: "주문", screen: "S-10", roles: ["general"] },
  { path: "/analysis", label: "분석", screen: "S-09", roles: ["general", "executive"] },
  { path: "/settings", label: "회사 설정", screen: "S-07", roles: ["general"] },
  { path: "/admin", label: "관리자", screen: "S-08", roles: ["admin"] },
];

// 메뉴에는 안 나오지만 여는 화면: 홈(폰 하단 탭의 첫 칸, 일반), 더보기(마지막 칸, 모든 역할), 앱 화면 시연(일반).
const EXTRA_PATHS: readonly { path: string; roles: readonly Role[] }[] = [
  { path: "/home", roles: ["general"] }, // 폰 앱의 홈(하단 탭 첫 칸). 웹 사이드바에는 넣지 않는다
  { path: "/more", roles: ROLES },
  { path: "/app-demo", roles: ["general"] },
];

const FIRST_SCREEN: Record<Role, string> = { general: "/inbox", admin: "/admin", executive: "/analysis" };

export const firstScreen = (role: Role) => FIRST_SCREEN[role];

// 로그인 뒤 가는 화면. 웹은 firstScreen 그대로이고, 폰(앱 화면)의 일반 역할만 홈에서 시작한다.
export const landingFor = (role: Role, mobile: boolean) => (role === "general" && mobile ? "/home" : firstScreen(role));

export const menuFor = (role: Role) => MENU.filter((item) => item.roles.includes(role));

// 하위 주소(/inbox/123)는 상위 메뉴와 같은 권한을 따른다. 목록에 없는 주소는 막는다.
export function canOpen(role: Role, pathname: string): boolean {
  const under = (path: string) => pathname === path || pathname.startsWith(`${path}/`);
  const item = MENU.find((m) => under(m.path)) ?? EXTRA_PATHS.find((m) => under(m.path));
  return item !== undefined && item.roles.includes(role);
}

// 폰 폭의 하단 탭(앱 화면). 일반은 5칸, 경영·관리자는 자기 화면과 더보기만 있다. icon은 화면의 Icon 이름이다.
export type TabItem = { path: string; label: string; icon: "home" | "inbox" | "send" | "box" | "chart" | "shield" | "more" };
const MORE_TAB: TabItem = { path: "/more", label: "더보기", icon: "more" };
export function tabsFor(role: Role): TabItem[] {
  if (role === "general") {
    return [
      { path: "/home", label: "홈", icon: "home" },
      { path: "/inbox", label: "접수함", icon: "inbox" },
      { path: "/approvals", label: "승인", icon: "send" },
      { path: "/orders", label: "주문", icon: "box" },
      MORE_TAB,
    ];
  }
  return role === "executive" ? [{ path: "/analysis", label: "분석", icon: "chart" }, MORE_TAB] : [{ path: "/admin", label: "관리자", icon: "shield" }, MORE_TAB];
}

// 쿠키·폼처럼 밖에서 온 값은 여기서 걸러 쓴다.
export function parseRole(value: unknown): Role | null {
  return ROLES.find((role) => role === value) ?? null;
}

// 로그인 뒤 돌아갈 주소. 같은 사이트의 경로만 허용한다("//evil.example", "https://…" 같은 값은 기본값으로).
export function safeNext(value: unknown, fallback = "/"): string {
  return typeof value === "string" && value.startsWith("/") && !value.startsWith("//") && !value.includes("\\") ? value : fallback;
}
