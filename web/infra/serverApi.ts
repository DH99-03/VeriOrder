import { cookies } from "next/headers";
import { ACCESS_TOKEN_COOKIE } from "./accessTokenCookie";
import { apiUrl } from "./apiOrigin";

// 서버 함수(/api/*)에 JSON을 보낸다. 로그인 쿠키의 토큰을 Authorization 머리글에 실어 보내고, 토큰은 브라우저 코드로 내려가지 않는다.
// 네트워크 오류는 status 0으로 돌려준다(화면은 "실패"로 안내한다).
export async function postJson(path: string, payload: unknown): Promise<{ status: number; body: unknown }> {
  const token = (await cookies()).get(ACCESS_TOKEN_COOKIE)?.value;
  if (!token) return { status: 401, body: null };
  try {
    const response = await fetch(await apiUrl(path), {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify(payload),
      cache: "no-store",
      signal: AbortSignal.timeout(30_000),
    });
    return { status: response.status, body: await response.json().catch(() => null) };
  } catch {
    return { status: 0, body: null };
  }
}
