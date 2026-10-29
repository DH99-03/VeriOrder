import { headers } from "next/headers";
import { buildApiUrl } from "../domain/apiUrl";

// 서버 함수(/api/*)의 주소. 로그인 토큰이 이 주소로 가므로 배포에서는 고정한 주소(APP_BASE_URL, 없으면 Vercel이 넣는 배포 주소)를 쓰고,
// 요청 머리글은 개발용 대체로만 쓴다. 운영에서 고정 주소가 하나도 없으면 오류로 멈춘다(호출하는 쪽이 "실패" 안내로 바꾼다).
// 로컬에서 파이썬 서버를 따로 띄울 때는 CHAT_API_ORIGIN으로 가리킨다.
export async function apiUrl(path: string): Promise<string> {
  const h = await headers();
  return buildApiUrl(path, {
    chatApiOrigin: process.env.CHAT_API_ORIGIN,
    appBaseUrl: process.env.APP_BASE_URL,
    vercelProductionUrl: process.env.VERCEL_PROJECT_PRODUCTION_URL,
    vercelUrl: process.env.VERCEL_URL,
    production: process.env.NODE_ENV === "production",
    proto: h.get("x-forwarded-proto"),
    host: h.get("host"),
  });
}
