// 서버 함수(/api/*) 주소를 정한다. 사용자 토큰이 이 주소로 가므로, 요청 머리글(Host)로 만든 주소보다 고정한 주소를 먼저 쓴다.
// 순서: ① 로컬에서 파이썬 서버를 따로 띄울 때의 CHAT_API_ORIGIN → ② 배포에서 정해 둔 APP_BASE_URL → ③ Vercel이 넣어 주는 배포 주소(VERCEL_PROJECT_PRODUCTION_URL, VERCEL_URL)
// → ④ 개발용으로만 요청 머리글. 운영(production)에서 ①~③이 모두 없으면 머리글로 만들지 않고 오류로 멈춘다(설정을 빠뜨려도 보호가 조용히 꺼지지 않게).
export type ApiOriginInput = {
  chatApiOrigin?: string;
  appBaseUrl?: string;
  vercelProductionUrl?: string; // Vercel이 넣는 운영 도메인(https:// 없이 호스트만)
  vercelUrl?: string; // Vercel이 넣는 이 배포의 주소(https:// 없이 호스트만)
  production?: boolean;
  proto?: string | null;
  host?: string | null;
};

export class ApiOriginError extends Error {}

// 값이 http(s)로 시작하는 완전한 주소이고 경로가 섞이지 않았는지 확인한다. 값 자체는 오류 문구에 넣지 않는다(토큰이 가는 주소라 노출하지 않는다).
function origin(value: string, name: string): string {
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    throw new ApiOriginError(`${name}이 올바른 주소(https://…)가 아니에요.`);
  }
  if ((url.protocol !== "https:" && url.protocol !== "http:") || (url.pathname !== "/" && url.pathname !== "") || url.search || url.hash) {
    throw new ApiOriginError(`${name}은 경로 없이 https://호스트 형태여야 해요.`);
  }
  return url.origin;
}

export function buildApiUrl(path: string, input: ApiOriginInput): string {
  const local = input.chatApiOrigin?.trim();
  if (local) return `${origin(local, "CHAT_API_ORIGIN")}${path}`;
  const base = input.appBaseUrl?.trim();
  if (base) return `${origin(base, "APP_BASE_URL")}${path}`;
  const vercel = input.vercelProductionUrl?.trim() || input.vercelUrl?.trim();
  if (vercel) return `${origin(`https://${vercel}`, "VERCEL_URL")}${path}`;
  if (input.production) throw new ApiOriginError("서버 함수 주소를 정할 수 없어요. APP_BASE_URL을 설정해 주세요.");
  return `${input.proto ?? "http"}://${input.host}${path}`;
}
