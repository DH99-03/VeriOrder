import { cache } from "react";
import { parseRole, type Role } from "../domain/access";
import { createSupabaseServer } from "../infra/supabase";
import { getDevRole } from "./devSession";

// 지금 로그인한 사람의 역할. Supabase 로그인(구글)이 우선이고, 없을 때만 개발용 가짜 로그인을 본다(그것도 켜져 있을 때만).
// 역할은 쿠키 값이 아니라 DB의 profiles.role에서 읽는다. 처음 로그인하면 DB 트리거가 profiles에 한 줄(역할 general)을 만든다.
// 로그인한 Supabase 사용자. getClaims()는 토큰 서명을 공개 키(ES256)로 이 서버에서 확인해 Supabase 인증 서버를 오가지 않는다
// (getUser()는 운영 로그에서 한 번에 약 0.65초였다). 대칭 키로 서명된 토큰이면 라이브러리가 getUser()로 대신 확인한다.
// 역할 읽기와 접수함 모드 판단이 같은 요청에서 함께 쓰도록 cache로 감싼다.
export const getAuthUser = cache(async (): Promise<{ id: string } | null> => {
  const supabase = await createSupabaseServer();
  if (!supabase) return null;
  const { data } = await supabase.auth.getClaims();
  const id = data?.claims.sub;
  return typeof id === "string" && id !== "" ? { id } : null;
});

export const getRole = cache(async (): Promise<Role | null> => {
  const user = await getAuthUser();
  if (user) {
    const supabase = (await createSupabaseServer())!;
    const profile = await supabase.from("profiles").select("role").eq("id", user.id).maybeSingle();
    return parseRole(profile.data?.role);
  }
  return getDevRole();
});
