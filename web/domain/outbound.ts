// 승인 대기함(S-05)의 규칙. 거래처로 나가는 메일은 AI·챗봇·사람이 만든 것 모두 담당자가 승인한 뒤에만 나간다(CLAUDE.md 6-3).
export type OutboundStatus = "pending" | "approved" | "sent" | "rejected";
export type CreatedBy = "ai" | "chatbot" | "person";

export const OUTBOUND_LABEL: Record<OutboundStatus, string> = {
  pending: "승인 대기",
  approved: "승인됨",
  sent: "발송됨",
  rejected: "반려",
};

export const CREATED_BY_LABEL: Record<CreatedBy, string> = { ai: "AI 초안", chatbot: "챗봇 초안", person: "담당자 작성" };

export type OutboundMail = {
  id: string;
  requestId: string;
  toAddress: string;
  subject: string;
  body: string;
  createdBy: CreatedBy;
  status: OutboundStatus;
  createdAt: string;
  decidedAt: string | null;
  sentAt: string | null;
  rejectReason: string | null;
};

export type Decision = { mail: OutboundMail; error: null } | { mail: OutboundMail; error: string };

const refuse = (mail: OutboundMail, error: string): Decision => ({ mail, error });

export function approveOutbound(mail: OutboundMail, now: Date): Decision {
  if (mail.status !== "pending") return refuse(mail, "이미 처리된 메일입니다");
  return { mail: { ...mail, status: "approved", decidedAt: now.toISOString() }, error: null };
}

// 승인된 메일만 보낸다. 승인 전에는 어떤 경로로도 보낼 수 없다(SC-007).
export function sendApproved(mail: OutboundMail, now: Date): Decision {
  if (mail.status !== "approved") return refuse(mail, "승인되지 않은 메일은 보낼 수 없습니다");
  return { mail: { ...mail, status: "sent", sentAt: now.toISOString() }, error: null };
}

export function rejectOutbound(mail: OutboundMail, reason: string, now: Date): Decision {
  if (mail.status !== "pending") return refuse(mail, "이미 처리된 메일입니다");
  if (reason.trim() === "") return refuse(mail, "반려 사유를 입력하세요");
  return { mail: { ...mail, status: "rejected", rejectReason: reason.trim(), decidedAt: now.toISOString() }, error: null };
}

export const countByStatus = (mails: readonly OutboundMail[], status: OutboundStatus) =>
  mails.filter((m) => m.status === status).length;

// 질문 메일 본문. 확인할 곳 이름("양파 · 단위")을 품목별로 묶어 사람이 쓴 문장처럼 만든다.
export function questionBody(customer: string, missing: readonly string[]): string {
  const byProduct = new Map<string, string[]>();
  for (const label of missing) {
    const [product, field] = label.split(" · ");
    byProduct.set(product, [...(byProduct.get(product) ?? []), field ?? ""].filter(Boolean));
  }
  const parts = [...byProduct].map(([product, fields]) => (fields.length ? `${product}의 ${fields.join("·")}` : product));
  const list = parts.join(", ");
  const last = list.charCodeAt(list.length - 1) - 0xac00; // 받침이 있으면 "을", 없으면 "를"
  const ask = parts.length ? `${list}${last >= 0 && last % 28 !== 0 ? "을" : "를"} 알려 주시면` : "내용을 확인해 주시면";
  return `${customer}님, 안녕하세요.\n${ask} 확인 후 등록하겠습니다.\n감사합니다.`;
}
