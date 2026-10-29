import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { ACCESS_TOKEN_COOKIE, accessTokenCookieOptions, accessTokenMaxAge } from "@/web/infra/accessTokenCookie";

// 로그인 토큰이 만료되기 전에 갱신해 쿠키에 다시 저장한다(Supabase 권장 방식). 설정이 비어 있으면 아무것도 하지 않는다.
// 서버 함수(챗봇·합의 저장)가 읽는 httpOnly 쿠키 sb-access-token도 같이 새 값으로 맞춘다. 로그인 세션이 없으면 지운다.
// 화면 접근 권한은 여기서 판단하지 않는다. 서버 화면 코드(requireAccess)와 DB(RLS)가 맡는다.
export async function proxy(request: NextRequest) {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  let response = NextResponse.next({ request });
  if (!url || !key) return response;

  const supabase = createServerClient(url, key, {
    cookies: {
      getAll: () => request.cookies.getAll(),
      setAll: (list) => {
        for (const { name, value } of list) request.cookies.set(name, value);
        response = NextResponse.next({ request });
        for (const { name, value, options } of list) response.cookies.set(name, value, options);
      },
    },
  });
  await supabase.auth.getClaims(); // 만료된 토큰은 갱신하고 서명은 공개 키로 여기서 확인한다(인증 서버 왕복 없음)

  const { data } = await supabase.auth.getSession();
  if (data.session) {
    const maxAge = accessTokenMaxAge(data.session.expires_at, Math.floor(Date.now() / 1000));
    response.cookies.set(ACCESS_TOKEN_COOKIE, data.session.access_token, accessTokenCookieOptions(maxAge, process.env.NODE_ENV === "production"));
  } else if (request.cookies.has(ACCESS_TOKEN_COOKIE)) {
    response.cookies.delete(ACCESS_TOKEN_COOKIE);
  }
  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp)$).*)"],
};
