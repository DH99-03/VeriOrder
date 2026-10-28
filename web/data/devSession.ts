import { cookies } from "next/headers";
import { parseRole, type Role } from "../domain/access";

const COOKIE_NAME = "dev-role";

// 개발용 가짜 로그인이 켜져 있는가. 서명 없는 쿠키라 배포 환경에서는 명시적으로 켜야 한다.
export const isDevLoginEnabled = () => process.env.NODE_ENV !== "production" || process.env.ALLOW_DEV_LOGIN === "1";

export async function getRole(): Promise<Role | null> {
  if (!isDevLoginEnabled()) return null;
  return parseRole((await cookies()).get(COOKIE_NAME)?.value);
}

// shortcut: 서명 없는 쿠키로 역할을 기억한다. Supabase 구글 로그인이 연결되면 이 파일만 바꾼다.
export async function setRole(role: Role) {
  (await cookies()).set(COOKIE_NAME, role, { httpOnly: true, sameSite: "lax", path: "/" });
}

export async function clearRole() {
  (await cookies()).delete(COOKIE_NAME);
}
