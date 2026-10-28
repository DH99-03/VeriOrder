"use server";

import { redirect } from "next/navigation";
import { parseRole } from "../../domain/access";
import { setMemberRole } from "../../data/mockPanels";
import { requireAccess } from "../auth/guard";

// 역할은 관리자만 바꾼다(FR-026). 화면이 아니라 서버가 관리자인지 확인한다.
export async function changeMemberRole(formData: FormData) {
  await requireAccess("/admin");
  const id = formData.get("id");
  const role = parseRole(formData.get("role"));
  if (typeof id !== "string" || !role) redirect("/admin?result=invalid");
  redirect(`/admin?result=${setMemberRole(id, role) ? "error" : "changed"}`);
}
