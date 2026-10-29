import { createServerClient } from "@supabase/ssr";
import { connection } from "next/server";
import { cookies } from "next/headers";

// 로그인에 쓰는 공개 설정(이름만 공개 변수이고 값은 환경변수에서 읽는다). 비어 있으면 Google 로그인은 꺼진 것으로 본다.
export function supabaseEnv(): { url: string; key: string } | null {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  return url && key ? { url, key } : null;
}

// 서버(화면 서버 코드, 라우트)에서 쓰는 Supabase 클라이언트. 로그인 쿠키를 읽어 사용자 권한으로 DB를 부른다(RLS가 적용된다).
// 화면 서버 코드에서는 쿠키를 쓸 수 없어 갱신 값 저장이 실패할 수 있는데, 갱신은 proxy.ts가 맡는다.
export async function createSupabaseServer() {
  // 클라이언트가 만들어질 때 세션 만료를 현재 시각으로 계산한다. 미리 그리는 단계에서 부르면 Next가 오류를 남기므로 요청이 올 때까지 기다린다.
  await connection();
  const env = supabaseEnv();
  if (!env) return null;
  const store = await cookies();
  return createServerClient(env.url, env.key, {
    cookies: {
      getAll: () => store.getAll(),
      setAll: (list) => {
        try {
          for (const { name, value, options } of list) store.set(name, value, options);
        } catch {
          // 화면 서버 코드에서 부른 경우: proxy.ts가 쿠키를 갱신하므로 무시한다.
        }
      },
    },
  });
}
