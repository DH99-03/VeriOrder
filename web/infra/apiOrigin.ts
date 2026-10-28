import { headers } from "next/headers";

// 서버 함수(/api/*)의 주소. 배포에서는 같은 주소이고, 로컬에서 파이썬 서버를 따로 띄울 때만 CHAT_API_ORIGIN으로 가리킨다.
export async function apiUrl(path: string): Promise<string> {
  const fixed = process.env.CHAT_API_ORIGIN;
  if (fixed) return `${fixed}${path}`;
  const h = await headers();
  return `${h.get("x-forwarded-proto") ?? "http"}://${h.get("host")}${path}`;
}
