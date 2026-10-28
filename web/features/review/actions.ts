"use server";

import { redirect } from "next/navigation";
import { needsAttention, sortInbox } from "../../domain/inbox";
import { applyEdits, approvalBlockers, editsFromForm, KNOWN_CUSTOMERS } from "../../domain/review";
import { getInboxItems } from "../../data/mockInbox";
import { addDraft, approveDraft } from "../../data/mockPanels";
import { approve, getReview, reject } from "../../data/mockReview";
import { requireAccess } from "../auth/guard";

const text = (formData: FormData, name: string) => {
  const value = formData.get(name);
  return typeof value === "string" ? value : null;
};

// 다음 "확인 필요" 건(접수함 정렬 순서)을 찾는다. 없으면 접수함으로 돌아간다.
function nextNeedPath(currentId: string): string {
  const next = sortInbox(getInboxItems()).find((i) => i.id !== currentId && needsAttention(i) && i.status === "requested");
  return next ? `/inbox/${encodeURIComponent(next.id)}` : "/inbox";
}

// 승인은 서버가 필수 값을 다시 확인한다. 화면에서 막는 것만으로는 부족하다(FR-024).
export async function approveRequest(formData: FormData) {
  await requireAccess("/inbox");
  const id = text(formData, "id") ?? "";
  const detail = getReview(id);
  if (!detail) redirect("/inbox");
  const edits = editsFromForm((name) => text(formData, name), detail.lines.length);
  const chosen = text(formData, "customer");
  const customer = detail.customerName ?? ((KNOWN_CUSTOMERS as readonly string[]).includes(chosen ?? "") ? chosen : null);
  if (approvalBlockers(detail, edits, customer).length > 0) redirect(`/inbox/${encodeURIComponent(id)}?result=blocked`);
  const { result, orderNo } = approve(id, applyEdits(detail, edits), customer ?? undefined);
  if (result !== "approved") redirect(`/inbox/${encodeURIComponent(id)}?result=${result}`);
  // 승인하면 다음 확인 필요 건으로 자동 이동하고, 도착한 화면에서 완료 토스트를 보인다.
  const query = new URLSearchParams({ result: "approved", order: orderNo ?? "" });
  redirect(`${nextNeedPath(id)}?${query}`);
}

// 반려는 사유가 있어야만 된다(FR-012).
export async function rejectRequest(formData: FormData) {
  await requireAccess("/inbox");
  const id = text(formData, "id") ?? "";
  const reason = (text(formData, "reason") ?? "").trim();
  const result = reason ? reject(id, reason) : "reason";
  redirect(result === "rejected" ? `${nextNeedPath(id)}?result=rejected` : `/inbox/${encodeURIComponent(id)}?result=${result}`);
}

// 질문 메일 초안은 승인 대기함에 올라간다. "발송 승인"을 누르면 그 자리에서 승인하고, "나중에 승인"이면 대기함에 남는다(B-18).
export async function submitQuestionMail(formData: FormData) {
  await requireAccess("/inbox");
  const id = text(formData, "id") ?? "";
  const intent = text(formData, "intent");
  const subject = (text(formData, "subject") ?? "").trim();
  const body = (text(formData, "body") ?? "").trim();
  if (!getReview(id) || !subject || !body) redirect(`/inbox/${encodeURIComponent(id)}?result=draft-invalid`);
  const draftId = addDraft(id, subject, body);
  if (intent === "approve") approveDraft(draftId);
  redirect(`/inbox/${encodeURIComponent(id)}?result=${intent === "approve" ? "mail-sent" : "mail-saved"}`);
}
