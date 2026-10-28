// 업로드 서버 함수(POST /api/mail_upload)의 응답을 접수함 안내 코드로 바꾼다. 화면은 이 코드로 정해 둔 한국어 문구만 보인다(docs/features/api-flow.md 3장).
export type UploadResult = "accepted" | "duplicate" | "taken" | "invalid" | "login" | "forbidden" | "failed";

export function uploadResultFor(status: number, body: unknown): UploadResult {
  if (status === 200) return (body as { duplicate?: unknown } | null)?.duplicate === true ? "duplicate" : "accepted";
  if (status === 409) return "taken"; // 다른 담당자가 이미 접수한 메일: 내용은 알리지 않는다
  if (status === 400 || status === 413 || status === 422) return "invalid";
  if (status === 401) return "login";
  if (status === 403) return "forbidden";
  return "failed";
}
