"use server";

import { redirect } from "next/navigation";
import { landingFor, parseRole } from "@/web/domain/access";
import { isMobileClient } from "@/web/infra/device";
import { clearRole, isDevLoginEnabled, setRole } from "@/web/data/devSession";

export async function signInAs(formData: FormData) {
  const role = parseRole(formData.get("role"));
  if (!role || !isDevLoginEnabled()) redirect("/login");
  await setRole(role);
  redirect(landingFor(role, await isMobileClient()));
}

export async function signOut() {
  await clearRole();
  redirect("/login");
}
