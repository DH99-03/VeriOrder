"use server";

import { redirect } from "next/navigation";
import { firstScreen, parseRole } from "@/web/domain/access";
import { clearRole, isDevLoginEnabled, setRole } from "@/web/data/devSession";

export async function signInAs(formData: FormData) {
  const role = parseRole(formData.get("role"));
  if (!role || !isDevLoginEnabled()) redirect("/login");
  await setRole(role);
  redirect(firstScreen(role));
}

export async function signOut() {
  await clearRole();
  redirect("/login");
}
