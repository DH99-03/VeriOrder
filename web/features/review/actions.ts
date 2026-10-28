"use server";

import { redirect } from "next/navigation";
import { applyEdits, approvalBlockers, editsFromForm } from "../../domain/review";
import { approve, getReview, reject } from "../../data/mockReview";
import { requireAccess } from "../auth/guard";

const text = (formData: FormData, name: string) => {
  const value = formData.get(name);
  return typeof value === "string" ? value : null;
};

// 승인은 서버가 필수 값을 다시 확인한다. 화면에서 버튼을 막는 것만으로는 부족하다(FR-024).
export async function approveRequest(formData: FormData) {
  await requireAccess("/inbox");
  const id = text(formData, "id") ?? "";
  const detail = getReview(id);
  if (!detail) redirect("/inbox");
  const edits = editsFromForm((name) => text(formData, name), detail.lines.length);
  const result = approvalBlockers(detail, edits).length > 0 ? "blocked" : approve(id, applyEdits(detail, edits));
  redirect(`/inbox/${encodeURIComponent(id)}?result=${result}`);
}

// 반려는 사유가 있어야만 된다(FR-012).
export async function rejectRequest(formData: FormData) {
  await requireAccess("/inbox");
  const id = text(formData, "id") ?? "";
  const reason = (text(formData, "reason") ?? "").trim();
  redirect(`/inbox/${encodeURIComponent(id)}?result=${reason ? reject(id, reason) : "reason"}`);
}
