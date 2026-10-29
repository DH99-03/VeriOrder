"use server";

import { cookies } from "next/headers";
import { apiUrl } from "../../infra/apiOrigin";
import { checkQuestion, errorMessage, MAX_HISTORY, parseReply, type ChatReply, type ChatTurn } from "./chat.ts";

export type AskResult = { ok: true; reply: ChatReply } | { ok: false; message: string };

// 로그인이 세우는 쿠키 이름. 토큰은 브라우저 코드에 내려보내지 않고 이 서버 동작에서만 읽어 /api/chat에 실어 보낸다.
// 쿠키는 구글 로그인이 마무리될 때 세우고(app/auth/callback, proxy.ts가 갱신, 이름은 web/infra/accessTokenCookie.ts의 ACCESS_TOKEN_COOKIE와 같다) 로그아웃에서 지운다.
const TOKEN_COOKIE = "sb-access-token";

// requestId: 접수 건 확인 화면에서 열었을 때만 있다. 질문 메일 초안은 그 접수 건에 딸려 올라간다.
export async function ask(rawQuestion: string, history: ChatTurn[], requestId: string | null = null): Promise<AskResult> {
  const checked = checkQuestion(rawQuestion);
  if (!checked.ok) return { ok: false, message: checked.message };
  const token = (await cookies()).get(TOKEN_COOKIE)?.value;
  if (!token) return { ok: false, message: errorMessage(401) };
  try {
    const response = await fetch(await apiUrl("/api/chat"), { // 토큰이 가는 주소라 요청 머리글이 아니라 고정 주소를 먼저 쓰는 공용 함수로 만든다
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ question: checked.question, history: history.slice(-MAX_HISTORY), ...(requestId ? { request_id: requestId } : {}) }),
      cache: "no-store",
      signal: AbortSignal.timeout(30_000),
    });
    if (!response.ok) return { ok: false, message: errorMessage(response.status) };
    const reply = parseReply(await response.json());
    return reply ? { ok: true, reply } : { ok: false, message: errorMessage(500) };
  } catch {
    return { ok: false, message: errorMessage(500) };
  }
}
