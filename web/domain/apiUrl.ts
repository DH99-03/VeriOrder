// 서버 함수(/api/*) 주소를 정한다. 사용자 토큰이 이 주소로 가므로, 요청 머리글(Host)로 만든 주소보다 고정한 주소를 먼저 쓴다.
// 순서: 로컬에서 파이썬 서버를 따로 띄울 때의 CHAT_API_ORIGIN → 배포에서 정해 둔 APP_BASE_URL → (개발용) 요청 머리글.
export type ApiOriginInput = { chatApiOrigin?: string; appBaseUrl?: string; proto?: string | null; host?: string | null };

const trimSlash = (value: string) => value.replace(/\/+$/, "");

export function buildApiUrl(path: string, input: ApiOriginInput): string {
  const fixed = input.chatApiOrigin?.trim() || input.appBaseUrl?.trim();
  if (fixed) return `${trimSlash(fixed)}${path}`;
  return `${input.proto ?? "http"}://${input.host}${path}`;
}
