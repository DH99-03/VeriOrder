import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { safeNext } from "@/web/domain/access";
import { createSupabaseServer } from "@/web/infra/supabase";
import { ACCESS_TOKEN_COOKIE, accessTokenCookieOptions, accessTokenMaxAge } from "@/web/infra/accessTokenCookie";

// 구글 로그인이 끝나고 돌아오는 주소. 받은 코드를 로그인 세션으로 바꾸고 첫 화면으로 보낸다.
// 세션과 함께 서버 함수(챗봇·합의 저장)가 읽는 httpOnly 쿠키 sb-access-token에도 접근 토큰을 세운다.
// 실패하면 이유를 코드로만 알리고 로그인 화면으로 돌려보낸다(오류 원문·토큰은 주소에 싣지 않는다).
export async function GET(request: Request) {
  const { searchParams, origin } = new URL(request.url);
  const code = searchParams.get("code");
  const fail = (reason: string) => NextResponse.redirect(`${origin}/login?e=${reason}`);

  if (searchParams.get("error")) return fail("denied");
  if (!code) return fail("failed");
  const supabase = await createSupabaseServer();
  if (!supabase) return fail("off");
  const { error } = await supabase.auth.exchangeCodeForSession(code);
  if (error) return fail("failed");

  const { data } = await supabase.auth.getSession();
  if (data.session) {
    const maxAge = accessTokenMaxAge(data.session.expires_at, Math.floor(Date.now() / 1000));
    (await cookies()).set(ACCESS_TOKEN_COOKIE, data.session.access_token, accessTokenCookieOptions(maxAge, process.env.NODE_ENV === "production"));
  }
  return NextResponse.redirect(`${origin}${safeNext(searchParams.get("next"))}`);
}
