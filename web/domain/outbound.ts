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
