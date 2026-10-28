"use server";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { landingFor, parseRole } from "@/web/domain/access";
import { isMobileClient } from "@/web/infra/device";
import { clearRole, isDevLoginEnabled, setRole } from "@/web/data/devSession";
import { ACCESS_TOKEN_COOKIE } from "@/web/infra/accessTokenCookie";
import { createSupabaseServer } from "@/web/infra/supabase";

export async function signInAs(formData: FormData) {
  const role = parseRole(formData.get("role"));
  if (!role || !isDevLoginEnabled()) redirect("/login");
  await setRole(role);
  redirect(landingFor(role, await isMobileClient()));
}

// 로그아웃: Supabase 세션, 개발용 역할 쿠키, 서버 함수용 접근 토큰 쿠키를 모두 지운다.
export async function signOut() {
  const supabase = await createSupabaseServer();
  await supabase?.auth.signOut();
  await clearRole();
  (await cookies()).delete(ACCESS_TOKEN_COOKIE);
  redirect("/login");
}
