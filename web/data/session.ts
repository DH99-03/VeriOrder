import type { User } from "@supabase/supabase-js";
import { cache } from "react";
import { parseRole, type Role } from "../domain/access";
import { createSupabaseServer } from "../infra/supabase";
import { timed } from "../infra/perf";
import { getDevRole } from "./devSession";

// 지금 로그인한 사람의 역할. Supabase 로그인(구글)이 우선이고, 없을 때만 개발용 가짜 로그인을 본다(그것도 켜져 있을 때만).
// 역할은 쿠키 값이 아니라 DB의 profiles.role에서 읽는다. 처음 로그인하면 DB 트리거가 profiles에 한 줄(역할 general)을 만든다.
// getUser()는 토큰을 Supabase 서버에서 확인한다. 같은 요청 안에서 여러 번 불러도 한 번만 묻도록 cache로 감싼다.
// 로그인한 Supabase 사용자. 토큰 확인은 Supabase 서버를 한 번 오가므로 역할 읽기와 접수함 모드 판단이 이 결과를 함께 쓴다.
export const getAuthUser = cache(async (): Promise<User | null> => {
  const supabase = await createSupabaseServer();
  if (!supabase) return null;
  const { data } = await timed("auth.getUser", () => supabase.auth.getUser());
  return data.user;
});

export const getRole = cache(async (): Promise<Role | null> => {
  const user = await getAuthUser();
  if (user) {
    const supabase = (await createSupabaseServer())!;
    const profile = await timed("profiles.role", () => supabase.from("profiles").select("role").eq("id", user.id).maybeSingle());
    return parseRole(profile.data?.role);
  }
  return getDevRole();
});
