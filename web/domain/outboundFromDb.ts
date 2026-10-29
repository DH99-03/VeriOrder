import type { CreatedBy, OutboundMail, OutboundStatus } from "./outbound.ts";

// DB 행(outbound_mails) → 보낼 메일 한 줄(OutboundMail). 화면은 OutboundMail만 알고 DB 모양을 모른다.
export type DbOutboundRow = {
  id: string;
  request_id: string;
  to_address: string;
  subject: string | null;
  body: string;
  created_by: string;
  status: string;
  created_at: string;
  approved_at: string | null;
  sent_at: string | null;
  failure_reason: string | null;
};

const STATUSES: readonly string[] = ["pending", "approved", "sent", "failed", "rejected"];

// 화면이 모르는 상태의 행은 잘못 보이지 않도록 건너뛴다(null).
export function toOutboundMail(row: DbOutboundRow): OutboundMail | null {
  if (!STATUSES.includes(row.status)) return null;
  const createdBy: CreatedBy = row.created_by === "ai" || row.created_by === "chatbot" ? row.created_by : "person";
  return {
    id: row.id,
    requestId: row.request_id,
    toAddress: row.to_address,
    subject: row.subject ?? "",
    body: row.body,
    createdBy,
    status: row.status as OutboundStatus,
    createdAt: row.created_at,
    decidedAt: row.approved_at,
    sentAt: row.sent_at,
    rejectReason: row.status === "rejected" || row.status === "failed" ? row.failure_reason : null, // 보내지 않은 사유와 보내기 실패 이유가 같은 칸이다. 보냄·승인됨에서는 예전 값이 남아 있어도 읽지 않는다
  };
}

export const toOutboundMails = (rows: readonly DbOutboundRow[]): OutboundMail[] =>
  rows.map(toOutboundMail).filter((m): m is OutboundMail => m !== null).sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt));
