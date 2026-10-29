"use server";

import { redirect } from "next/navigation";
import { inboxMode } from "../../data/inboxSource";
import { getInboxItems } from "../../data/mockInbox";
import { addDraft, approveDraft, rejectDraft } from "../../data/mockPanels";
import { outboundResultFor, sendResultFor } from "../../domain/outbound";
import { postJson } from "../../infra/serverApi";
import { requireAccess } from "../auth/guard";

const text = (formData: FormData, name: string) => {
  const value = formData.get(name);
  return typeof value === "string" ? value : "";
};

// 일반(영업지원팀)만 보내기·보내지 않기를 정한다. 서버가 상태를 다시 확인하므로 두 번 눌러도 한 번만 처리된다.
// 실제 DB에서는 /api/outbound_decide를 부른다. "보내기"는 마지막으로 다듬은 제목·본문을 함께 보낸다. 서버의 발송 스위치가 켜져 있으면 승인과 함께 Gmail로 실제로 보낸다.
export async function approveMail(formData: FormData) {
  await requireAccess("/approvals");
  if ((await inboxMode()) === "db") {
    // 다시 보내기(실패한 메일)는 제목·본문 칸이 없어 비어 있으므로 보내지 않는다(서버는 빈 글을 거절한다)
    const edits = Object.fromEntries((["subject", "body"] as const).map((name) => [name, text(formData, name)]).filter(([, value]) => value !== ""));
    const { status, body } = await postJson("/api/outbound_decide", { outbound_id: text(formData, "id"), action: "send", ...edits });
    redirect(`/approvals?result=${sendResultFor(status, body)}`);
  }
  redirect(`/approvals?result=${approveDraft(text(formData, "id")) ? "closed" : "approved"}`);
}

export async function rejectMail(formData: FormData) {
  await requireAccess("/approvals");
  const reason = text(formData, "reason").trim();
  if (reason && (await inboxMode()) === "db") {
    const { status } = await postJson("/api/outbound_decide", { outbound_id: text(formData, "id"), action: "reject", reason });
    redirect(`/approvals?result=${outboundResultFor(status, "rejected")}`);
  }
  const error = reason ? rejectDraft(text(formData, "id"), reason) : "reason";
  redirect(`/approvals?result=${error === null ? "rejected" : error === "reason" ? "reason" : "closed"}`);
}

// 직접 쓴 메일을 보낼 메일함에 '보내기 전'으로 올린다(접수 건 하나에 딸린다). 보내기는 보낼 메일함에서 정한다.
export async function composeMail(formData: FormData) {
  await requireAccess("/approvals");
  const [requestId, subject, body] = [text(formData, "request_id"), text(formData, "subject").trim(), text(formData, "body").trim()];
  if (!requestId || !subject || !body) redirect("/approvals?result=invalid");
  if ((await inboxMode()) === "db") {
    const { status } = await postJson("/api/outbound_save", { request_id: requestId, subject, body, created_by: "person" });
    redirect(`/approvals?result=${outboundResultFor(status, "saved")}`);
  }
  if (!getInboxItems().some((item) => item.id === requestId)) redirect("/approvals?result=gone");
  addDraft(requestId, subject, body, "person");
  redirect("/approvals?result=saved");
}
