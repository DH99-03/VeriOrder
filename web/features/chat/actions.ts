"use server";

import { cookies, headers } from "next/headers";
import { checkQuestion, errorMessage, MAX_HISTORY, parseReply, type ChatReply, type ChatTurn } from "./chat.ts";

export type AskResult = { ok: true; reply: ChatReply } | { ok: false; message: string };

// 로그인이 세우는 쿠키 이름. 토큰은 브라우저 코드에 내려보내지 않고 이 서버 동작에서만 읽어 /api/chat에 실어 보낸다.
// shortcut: 로그인(Supabase)이 이 쿠키를 아직 세우지 않는다, 로그인 연결 때 쿠키 이름만 맞춘다.
const TOKEN_COOKIE = "sb-access-token";

async function chatUrl(): Promise<string> {
  const fixed = process.env.CHAT_API_ORIGIN; // 로컬에서 파이썬 서버를 따로 띄울 때만 쓴다
  if (fixed) return `${fixed}/api/chat`;
  const h = await headers();
  return `${h.get("x-forwarded-proto") ?? "http"}://${h.get("host")}/api/chat`;
}

export async function ask(rawQuestion: string, history: ChatTurn[]): Promise<AskResult> {
  const checked = checkQuestion(rawQuestion);
  if (!checked.ok) return { ok: false, message: checked.message };
  const token = (await cookies()).get(TOKEN_COOKIE)?.value;
  if (!token) return { ok: false, message: errorMessage(401) };
  try {
    const response = await fetch(await chatUrl(), {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ question: checked.question, history: history.slice(-MAX_HISTORY) }),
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
