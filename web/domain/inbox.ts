import type { AiStage, RequestStatus } from "./requestLabels.ts";

// 접수함(S-02)의 순수 규칙: 정렬, 요약 숫자, 업로드 접수(중복 방지), 메일 머리글 읽기.
export type MailFormat = "본문" | "엑셀 첨부" | "PDF 첨부" | "첨부 있음";

export type InboxItem = {
  id: string;
  messageId: string;
  subject: string;
  sender: string;
  customerName: string | null; // 식별하지 못하면 null(담당자가 고른다, EC-4)
  format: MailFormat;
  status: RequestStatus;
  stage: AiStage;
  receivedAt: string; // 접수한 시각(ISO)
  source: "upload" | "gmail";
  // 아래 셋은 AI가 읽은 뒤에 생기는 값이다. 사람이 확인하기 전 값이라 화면에 "추출값(미확인)"으로 보인다.
  line: { product: string | null; quantity: string | null; unit: string | null; more: number } | null;
  judgement: { kind: "new" | "revision" | "duplicate"; basis: string; low: boolean } | null;
  reason: string | null; // "확인 필요"인 이유(예: 단위 누락)
  read?: boolean; // AI가 이미 읽었는가(성공한 추출 기록이 있음). 읽은 품목이 0개여도 읽은 것이다. 없으면 line이 있는지로 본다
  bodyText?: string | null; // 메일 본문 앞부분(DB 건만). 추출 전이라 값이 비어 있어도 원문은 보여 주려는 것이다
  extraction?: unknown; // 가장 최근에 성공한 추출 결과 JSON(DB 건만, 없으면 null). 상세의 정리 결과와 근거를 만든다
};

export type ParsedMail = { messageId: string; sender: string; subject: string; format: MailFormat };

export const MAX_EML_BYTES = 1_000_000;

export const needsAttention = (item: InboxItem) => item.stage === "needs_review";

// 주의가 필요한 건이 항상 위, 그 안에서는 최신순(IA 5장).
export function sortInbox(items: readonly InboxItem[]): InboxItem[] {
  return [...items].sort(
    (a, b) =>
      Number(needsAttention(b)) - Number(needsAttention(a)) || b.receivedAt.localeCompare(a.receivedAt),
  );
}

// 정렬 선택: 기본은 확인 필요 먼저(IA 5장). 거래처 미식별은 거래처순에서 항상 뒤로 보낸다.
export const SORT_OPTIONS = { attention: "확인 필요 먼저", newest: "최신순", oldest: "오래된순", customer: "거래처순" } as const;
export type SortOption = keyof typeof SORT_OPTIONS;
export const isSortOption = (v: unknown): v is SortOption => typeof v === "string" && v in SORT_OPTIONS;

export function sortInboxBy(items: readonly InboxItem[], option: SortOption): InboxItem[] {
  if (option === "attention") return sortInbox(items);
  if (option === "customer") {
    return [...items].sort((a, b) => {
      if ((a.customerName === null) !== (b.customerName === null)) return a.customerName === null ? 1 : -1;
      return (a.customerName ?? "").localeCompare(b.customerName ?? "") || b.receivedAt.localeCompare(a.receivedAt);
    });
  }
  const sign = option === "oldest" ? 1 : -1;
  return [...items].sort((a, b) => sign * a.receivedAt.localeCompare(b.receivedAt));
}

// 홈의 "최근 접수": 조건(전체·확인 필요·신청 등)에 맞는 건을 최신순으로 몇 건만 보인다.
export const recentItems = (items: readonly InboxItem[], filter: InboxFilter, now: Date, limit = 5): InboxItem[] =>
  sortInboxBy(filterInbox(items, filter, "", now), "newest").slice(0, limit);

// 쪽 이동: 범위를 벗어난 쪽 번호는 가까운 쪽으로 맞춘다.
export function pageOf<T>(items: readonly T[], page: number, size: number) {
  const pages = Math.max(1, Math.ceil(items.length / size));
  const current = Math.min(pages, Math.max(1, Math.floor(page) || 1));
  return { items: items.slice((current - 1) * size, current * size), page: current, pages };
}

const dayKey = (date: Date) => date.toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" });

// shortcut: "승인 대기"는 요청 상태가 '신청'인 건 수로 센다. 승인 대기함(S-05)의 발송 대기와는 다른 값이라 정해지면 다시 맞춘다.
export function summarize(items: readonly InboxItem[], now: Date) {
  const today = dayKey(now);
  return {
    todayCount: items.filter((i) => dayKey(new Date(i.receivedAt)) === today).length,
    needsReview: items.filter((i) => needsAttention(i) && i.status === "requested").length,
    pendingApproval: items.filter((i) => i.status === "requested").length,
  };
}

export type InboxFilter = "all" | "need" | "requested" | "approved" | "processing" | "done" | "rejected" | "today";
export const isInboxFilter = (value: unknown): value is InboxFilter =>
  value === "all" || value === "need" || value === "today" || ["requested", "approved", "processing", "done", "rejected"].includes(value as string);

// 요약 숫자를 누르면 그 조건으로 걸러 보이고, 검색은 거래처·제목·품목에서 찾는다. 처리한 건은 "완료" 필터에 남는다.
export function filterInbox(items: readonly InboxItem[], filter: InboxFilter, query: string, now: Date): InboxItem[] {
  const q = query.trim().toLowerCase();
  const today = dayKey(now);
  return items.filter((item) => {
    const byFilter =
      filter === "need" ? needsAttention(item) && item.status === "requested"
      : filter === "today" ? dayKey(new Date(item.receivedAt)) === today
      : filter === "all" ? true
      : item.status === filter;
    const haystack = [item.customerName, item.subject, item.sender, item.line?.product].join(" ").toLowerCase();
    return byFilter && (q === "" || haystack.includes(q));
  });
}

// 줄 앞 아이콘: 색에만 의존하지 않도록 글자 상태와 함께 쓴다.
export function rowIcon(item: InboxItem): string {
  if (item.status === "done") return "✓";
  if (item.status === "rejected") return "✕";
  if (needsAttention(item)) return "⚠";
  if (item.judgement?.kind === "revision") return "✎";
  if (item.stage === "awaiting_reply") return "◷";
  return "";
}

// shortcut: 머리글만 읽는다. 인코딩된 제목(=?UTF-8?B?…)은 그대로 보이고, 첨부 종류는 구분하지 않는다. 실제 읽기는 서버의 메일 파서가 한다.
export function parseEmlHeaders(text: string): ParsedMail | null {
  const head = text.split(/\r?\n\r?\n/, 1)[0].replace(/\r?\n[ \t]+/g, " ");
  const get = (name: string) => head.match(new RegExp(`^${name}:[ \\t]*(.*)$`, "im"))?.[1].trim();
  const messageId = get("Message-ID")?.replace(/^<|>$/g, "");
  const sender = get("From");
  if (!messageId || !sender) return null;
  const isMultipart = /^content-type:\s*multipart/im.test(head);
  return { messageId, sender, subject: get("Subject") || "(제목 없음)", format: isMultipart ? "첨부 있음" : "본문" };
}

export type UploadOutcome = "accepted" | "duplicate";

// 같은 Message-ID는 새 접수 건을 만들지 않는다(FR-002).
export function acceptUpload(
  items: readonly InboxItem[],
  mail: ParsedMail,
  meta: { id: string; now: Date },
): { items: InboxItem[]; outcome: UploadOutcome } {
  if (items.some((item) => item.messageId === mail.messageId)) return { items: [...items], outcome: "duplicate" };
  const created: InboxItem = {
    id: meta.id,
    ...mail,
    customerName: null,
    status: "requested",
    stage: "classified",
    receivedAt: meta.now.toISOString(),
    source: "upload",
    line: null,
    judgement: null,
    reason: null,
  };
  return { items: [created, ...items], outcome: "accepted" };
}

export const formatReceivedAt = (iso: string) =>
  new Intl.DateTimeFormat("ko-KR", {
    timeZone: "Asia/Seoul",
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
