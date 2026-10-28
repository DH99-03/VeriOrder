import { NextResponse } from "next/server";
import { safeNext } from "@/web/domain/access";
import { createSupabaseServer } from "@/web/infra/supabase";

// 구글 로그인이 끝나고 돌아오는 주소. 받은 코드를 로그인 세션으로 바꾸고 첫 화면으로 보낸다.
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
  return NextResponse.redirect(`${origin}${safeNext(searchParams.get("next"))}`);
}
