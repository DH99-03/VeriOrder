import { createBrowserClient } from "@supabase/ssr";

// 브라우저에서 구글 로그인을 시작할 때만 쓴다. 비밀 키가 아니라 공개 anon 키다(service_role 키는 화면 코드에 넣지 않는다, CLAUDE.md 5장).
// 공개 변수는 이름을 그대로 적어야 빌드가 값을 넣어 준다.
export function createSupabaseBrowser() {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const key = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  return url && key ? createBrowserClient(url, key) : null;
}
