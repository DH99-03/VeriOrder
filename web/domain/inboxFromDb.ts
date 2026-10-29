import type { InboxItem, MailFormat } from "./inbox.ts";
import type { AiStage, RequestStatus } from "./requestLabels.ts";
import type { ReviewDetail } from "./review.ts";
import { toReviewDetail } from "./reviewFromDb.ts";

// DB 행(requests + 메일 + 추출 결과) → 접수함 카드 모양(InboxItem). 화면은 InboxItem만 알고 DB 모양을 모른다.
export type DbInboxRow = {
  id: string;
  status: RequestStatus;
  ai_stage: AiStage;
  created_at: string;
  mail_messages: {
    message_id: string;
    source: "upload" | "gmail";
    from_address: string;
    subject: string | null;
    body_text?: string | null;
    mail_attachments: { filename: string }[] | null;
  } | null;
  extractions: { status: string; created_at: string; raw_json: unknown }[] | null;
};

// 발신 주소(소문자) → 거래처 이름. customer_senders와 customers에서 만든다.
export type SenderMap = ReadonlyMap<string, string>;

const text = (field: unknown): string | null => {
  const value = (field as { value?: unknown } | null | undefined)?.value;
  return typeof value === "string" && value.trim() !== "" ? value : null;
};

// "이름 <a@b.c>" 형태에서도 주소만 뽑아 소문자로 맞춘다.
export const senderKey = (from: string) => (from.match(/<([^>]+)>/)?.[1] ?? from).trim().toLowerCase();

function formatOf(files: readonly { filename: string }[]): MailFormat {
  const names = files.map((f) => f.filename.toLowerCase());
  if (names.some((n) => /\.(xlsx?|csv)$/.test(n))) return "엑셀 첨부";
  if (names.some((n) => n.endsWith(".pdf"))) return "PDF 첨부";
  return names.length > 0 ? "첨부 있음" : "본문";
}

type ExtractedLine = { product: string | null; quantity: string | null; unit: string | null; ambiguous: boolean };

function latestExtraction(row: DbInboxRow): unknown {
  const ok = (row.extractions ?? []).filter((e) => e.status === "ok").sort((a, b) => a.created_at.localeCompare(b.created_at));
  return ok.at(-1)?.raw_json ?? null;
}

// 가장 최근에 성공한 추출 결과의 품목 줄. 읽을 수 없는 모양이면 빈 목록으로 본다(화면이 깨지지 않게).
function linesOf(row: DbInboxRow): ExtractedLine[] {
  const raw = (latestExtraction(row) as { lines?: unknown } | null)?.lines;
  if (!Array.isArray(raw)) return [];
  return raw.map((line: Record<string, unknown>) => ({
    product: text(line?.product_name),
    quantity: text(line?.quantity),
    unit: text(line?.unit),
    ambiguous: ["product_name", "quantity", "unit", "unit_price"].some((k) => (line?.[k] as { ambiguous?: unknown } | undefined)?.ambiguous === true),
  }));
}

// "확인 필요"인 이유는 DB에 저장되어 있지 않다. 저장된 값으로 알 수 있는 것만 말하고, 모르면 일반 문구를 쓴다.
// shortcut: 단가 편차 같은 검증 결과는 업로드 응답에만 있고 저장되지 않아 이유로 보이지 못한다. 저장 칸이 생기면 그것을 읽는다.
function reasonOf(stage: AiStage, customerName: string | null, lines: readonly ExtractedLine[], read: boolean): string | null {
  if (stage !== "needs_review") return null;
  if (read && lines.length === 0) return "읽은 품목 없음"; // 인사말만 있는 메일 등. 품목이 없으면 다른 이유보다 먼저 알린다
  if (customerName === null) return "거래처 미식별";
  if (lines.some((l) => l.unit === null)) return "단위 누락";
  if (lines.some((l) => l.ambiguous)) return "불확실한 값";
  return "확인 필요";
}

const BODY_PREVIEW_MAX = 1200;

// 접수함 패널에 보이는 본문. 목록 한 번에 최대 200건을 읽으므로 앞부분만 쓰고, 빈 본문은 null로 둬서 빈 칸을 원문처럼 보이지 않는다.
export function bodyPreview(text: string | null | undefined): string | null {
  const cleaned = (text ?? "").replace(/\r\n?/g, "\n").replace(/\n{3,}/g, "\n\n").trim();
  if (cleaned === "") return null;
  return cleaned.length > BODY_PREVIEW_MAX ? `${cleaned.slice(0, BODY_PREVIEW_MAX)}…` : cleaned;
}

export function toInboxItem(row: DbInboxRow, senders: SenderMap): InboxItem | null {
  const mail = row.mail_messages;
  if (!mail) return null; // 메일 없이 요청만 보이는 일은 없어야 한다. 보이면 건너뛴다.
  const customerName = senders.get(senderKey(mail.from_address)) ?? null;
  const lines = linesOf(row);
  const first = lines[0];
  const read = (row.extractions ?? []).some((e) => e.status === "ok");
  return {
    id: row.id,
    messageId: mail.message_id,
    subject: mail.subject?.trim() || "(제목 없음)",
    sender: mail.from_address,
    customerName,
    format: formatOf(mail.mail_attachments ?? []),
    status: row.status,
    stage: row.ai_stage,
    receivedAt: row.created_at,
    source: mail.source,
    line: first ? { product: first.product, quantity: first.quantity, unit: first.unit, more: lines.length - 1 } : null,
    judgement: null, // shortcut: 신규·수정 판정은 저장되지 않는다. 화면은 null이면 "신규"로 보인다.
    reason: reasonOf(row.ai_stage, customerName, lines, read),
    read,
    bodyText: bodyPreview(mail.body_text),
    extraction: latestExtraction(row),
  };
}

// 접수함 오른쪽 상세의 정리 결과와 근거. 확인 화면(S-03)과 같은 변환을 쓰되, 목록이 이미 읽은 값만 쓰고 DB를 다시 읽지 않는다.
// 아직 AI가 읽지 않은 건은 null이라 화면은 원문 미리보기를 보인다.
export function reviewLookup(items: readonly InboxItem[]): (id: string) => ReviewDetail | null {
  const byId = new Map(items.map((item) => [item.id, item]));
  return (id) => {
    const item = byId.get(id);
    if (!item || item.extraction == null) return null;
    return toReviewDetail({ id, senderAddress: item.sender, bodyText: item.bodyText ?? "", customerName: item.customerName, rawJson: item.extraction });
  };
}

export function toInboxItems(rows: readonly DbInboxRow[], senders: SenderMap): InboxItem[] {
  return rows.map((row) => toInboxItem(row, senders)).filter((item): item is InboxItem => item !== null);
}

// 한 번에 읽는 건수(limit)보다 전체가 많으면 어디까지 보이는지 알려 준다. 말없이 잘리면 합계와 단계 비율이 틀려 보인다.
export function truncationNotice(total: number | null, shown: number): string | null {
  return total !== null && total > shown ? `최근 ${shown}건만 보여요(전체 ${total}건). 오래된 접수 건은 아직 이 화면에서 열 수 없어요.` : null;
}
