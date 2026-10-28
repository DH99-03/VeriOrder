import { headers } from "next/headers";

// 폰 브라우저인가. Chromium 계열이 요청마다 보내는 Sec-CH-UA-Mobile 값(?1)을 본다. 알 수 없으면 웹으로 본다.
export async function isMobileClient(): Promise<boolean> {
  return (await headers()).get("sec-ch-ua-mobile") === "?1";
}
