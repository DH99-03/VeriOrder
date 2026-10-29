// 보낼 메일함(S-05, 예전 이름 승인 대기함)의 규칙. 거래처로 나가는 메일은 AI·챗봇·사람이 만든 것 모두 담당자가 승인한 뒤에만 나간다(CLAUDE.md 6-3).
export type OutboundStatus = "pending" | "approved" | "sent" | "failed" | "rejected";
export type CreatedBy = "ai" | "chatbot" | "person";

export const OUTBOUND_LABEL: Record<OutboundStatus, string> = {
  pending: "보내기 전",
  approved: "보내기 승인됨",
  sent: "보냄",
  failed: "보내기 실패",
  rejected: "보내지 않음",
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

// 서버(/api/outbound_decide)의 응답 코드를 보낼 메일함 안내 코드로. 문구는 화면이 정해 둔 것만 보인다.
export type OutboundResult = "approved" | "rejected" | "saved" | "sent" | "send-failed" | "needs-gmail" | "closed" | "gone" | "login" | "forbidden" | "invalid" | "failed";
export function outboundResultFor(status: number, done: "approved" | "rejected" | "saved"): OutboundResult {
  if (status === 200) return done;
  if (status === 409) return "closed"; // 이미 처리된 메일
  if (status === 404) return "gone"; // 없거나 내 접수 건의 메일이 아님(있는지도 알리지 않는다)
  if (status === 412) return "needs-gmail"; // 보낼 Gmail이 없거나 보내기 권한이 없다(메일은 바뀌지 않았다)
  if (status === 401) return "login";
  if (status === 403) return "forbidden";
  if (status === 400) return "invalid";
  return "failed";
}

// "보내기"의 안내 코드. 서버가 200이어도 실제 결과는 메일 상태에 있다: 보냄(sent), 보내기 실패(failed), 발송이 꺼져 상태만 바뀜(approved).
export function sendResultFor(status: number, body: unknown): OutboundResult {
  if (status === 200) {
    const sent = (body as { outbound?: { status?: unknown } } | null)?.outbound?.status;
    if (sent === "sent") return "sent";
    if (sent === "failed") return "send-failed";
  }
  return outboundResultFor(status, "approved");
}
