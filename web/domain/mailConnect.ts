// 메일 연결(S-11)의 순수 규칙. 계약은 docs/features/gmail-connect.md 3장.
// 구글 로그인(앱에 들어오는 일)과 Gmail 읽기 권한(메일을 읽는 일)은 다른 동의라서 따로 받는다.

// 구글 동의 화면에서 돌아올 때 주소에 붙는 ?gmail= 값, 그리고 화면이 스스로 정하는 값. 정해 둔 문구만 보이고 주소의 글자는 그대로 보이지 않는다.
export type MailNoticeCode = "connected" | "denied" | "invalid" | "taken" | "failed" | "disconnected" | "login" | "forbidden" | "mock" | "disconnect-failed";
export const MAIL_NOTICES: Record<MailNoticeCode, { text: string; urgent: boolean }> = {
  connected: { text: "Gmail을 연결했어요. 새 메일은 5분마다 확인해서 내 접수함에 넣어요.", urgent: false },
  denied: { text: "연결을 취소했어요. 다시 연결하려면 아래 버튼을 눌러 주세요.", urgent: false },
  invalid: { text: "연결 요청이 올바르지 않거나 시간(10분)이 지났어요. 처음부터 다시 연결해 주세요.", urgent: true },
  taken: { text: "이 Gmail은 이미 다른 계정이 연결해 두었어요. 그 계정의 접수함으로 메일이 들어가고 있어서 여기서는 연결하지 않았어요. 내 Gmail을 골랐는지 확인하거나, 그 계정에서 연결을 해제한 뒤 다시 연결해 주세요.", urgent: true },
  failed: { text: "연결하지 못했어요. 구글 또는 서버에 문제가 있어요. 잠시 뒤 다시 시도하고, 계속되면 관리자에게 알려 주세요.", urgent: true },
  disconnected: { text: "연결을 해제했어요. 이미 접수한 메일은 그대로 남아 있어요.", urgent: false },
  "disconnect-failed": { text: "연결을 해제하지 못했어요. 잠시 뒤 다시 시도해 주세요.", urgent: true },
  login: { text: "로그인 정보를 확인하지 못했어요. 다시 로그인한 뒤 연결해 주세요.", urgent: true },
  forbidden: { text: "메일 연결은 영업지원팀(일반) 계정만 할 수 있어요. 계정 역할을 확인해 주세요.", urgent: true },
  mock: { text: "지금은 개발용 로그인(시험 자료)이라 실제 Gmail을 연결할 수 없어요. 구글로 로그인한 뒤 연결해 주세요.", urgent: true },
};

export const isMailNoticeCode = (value: unknown): value is MailNoticeCode => typeof value === "string" && Object.hasOwn(MAIL_NOTICES, value);

// 서버 함수(POST /api/gmail_connect_start)의 응답 → 화면 동작. 이동 주소는 구글 로그인 주소일 때만 받는다(서버 응답이 바뀌어도 엉뚱한 곳으로 보내지 않는다).
export type StartOutcome = { kind: "go"; url: string } | { kind: "notice"; code: MailNoticeCode };
export const GOOGLE_CONSENT_HOST = "accounts.google.com";

export function isGoogleConsentUrl(value: unknown): value is string {
  if (typeof value !== "string") return false;
  try {
    const url = new URL(value);
    return url.protocol === "https:" && url.hostname === GOOGLE_CONSENT_HOST;
  } catch {
    return false;
  }
}

export function startOutcomeFor(status: number, body: unknown): StartOutcome {
  if (status === 200) {
    const url = (body as { url?: unknown } | null)?.url;
    return isGoogleConsentUrl(url) ? { kind: "go", url } : { kind: "notice", code: "failed" };
  }
  if (status === 401) return { kind: "notice", code: "login" };
  if (status === 403) return { kind: "notice", code: "forbidden" };
  return { kind: "notice", code: "failed" };
}

// 연결 상태 줄(mail_connections: account_email, status, connected_at, last_checked_at).
export type DbConnection = { id: string; account_email: string; status: string; connected_at: string; last_checked_at: string | null };
export type ConnectionView = {
  id: string;
  email: string;
  label: string;
  tone: "ok" | "warn";
  needsReconnect: boolean;
  checkedAt: string | null; // 마지막 확인 시각(ISO). 아직 확인 전이면 null
  connectedAt: string;
};

const STATUS: Record<string, { label: string; tone: "ok" | "warn"; needsReconnect: boolean }> = {
  connected: { label: "연결됨", tone: "ok", needsReconnect: false },
  expired: { label: "다시 연결해 주세요", tone: "warn", needsReconnect: true }, // 구글이 열쇠를 거부했다는 뜻
  revoked: { label: "연결이 해제됐어요(구글에서 권한을 거둠)", tone: "warn", needsReconnect: true },
};

export function toConnectionView(row: DbConnection): ConnectionView {
  const status = STATUS[row.status] ?? { label: "상태를 알 수 없어요", tone: "warn" as const, needsReconnect: true };
  return { id: row.id, email: row.account_email, ...status, checkedAt: row.last_checked_at, connectedAt: row.connected_at };
}

// 오래된 연결(다시 연결이 필요한 것)이 위로 오고, 같은 상태끼리는 최근에 연결한 것이 먼저다.
export function toConnectionViews(rows: readonly DbConnection[]): ConnectionView[] {
  return rows
    .map(toConnectionView)
    .sort((a, b) => Number(b.needsReconnect) - Number(a.needsReconnect) || b.connectedAt.localeCompare(a.connectedAt));
}
