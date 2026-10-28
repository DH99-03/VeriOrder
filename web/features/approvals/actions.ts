"use server";

import { redirect } from "next/navigation";
import { approveDraft, rejectDraft } from "../../data/mockPanels";
import { requireAccess } from "../auth/guard";

const text = (formData: FormData, name: string) => {
  const value = formData.get(name);
  return typeof value === "string" ? value : "";
};

// 일반(영업지원팀)만 승인·반려한다. 서버가 상태를 다시 확인하므로 두 번 눌러도 한 번만 처리된다.
export async function approveMail(formData: FormData) {
  await requireAccess("/approvals");
  redirect(`/approvals?result=${approveDraft(text(formData, "id")) ? "closed" : "approved"}`);
}

export async function rejectMail(formData: FormData) {
  await requireAccess("/approvals");
  const reason = text(formData, "reason").trim();
  const error = reason ? rejectDraft(text(formData, "id"), reason) : "reason";
  redirect(`/approvals?result=${error === null ? "rejected" : error === "reason" ? "reason" : "closed"}`);
}
