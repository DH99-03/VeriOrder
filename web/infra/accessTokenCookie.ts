// 챗봇·합의 저장 같은 서버 함수 호출이 읽는 로그인 접근 토큰 쿠키(한솔 챗봇 서버가 이 이름으로 읽는다, web/features/chat/actions.ts).
// httpOnly라서 브라우저 코드(자바스크립트)는 읽지 못하고 서버 코드만 읽는다. 토큰 값은 로그·화면·주소에 싣지 않는다.
export const ACCESS_TOKEN_COOKIE = "sb-access-token";

const DEFAULT_SECONDS = 3600;

// 토큰이 끝나는 시각(초 단위 epoch)까지 남은 초. 값이 없거나 이미 지났으면 기본값/0으로 안전하게 돌려준다.
export function accessTokenMaxAge(expiresAtSec: number | null | undefined, nowSec: number): number {
  if (typeof expiresAtSec !== "number" || !Number.isFinite(expiresAtSec)) return DEFAULT_SECONDS;
  return Math.max(0, Math.floor(expiresAtSec - nowSec));
}

// 운영(https)에서만 secure를 켠다. 개발 서버(http://localhost)에서는 secure 쿠키가 저장되지 않기 때문이다.
export function accessTokenCookieOptions(maxAgeSec: number, production: boolean) {
  return { httpOnly: true, sameSite: "lax" as const, path: "/", secure: production, maxAge: maxAgeSec };
}
