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
