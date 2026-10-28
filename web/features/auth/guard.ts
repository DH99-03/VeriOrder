import { redirect } from "next/navigation";
import { canOpen, type Role } from "../../domain/access";
import { getRole } from "../../data/devSession";

// 화면 서버 코드 맨 앞에서 부른다. 권한이 없으면 화면 내용을 만들기 전에 돌려보낸다(FR-027, FR-028).
export async function requireAccess(pathname: string): Promise<Role> {
  const role = await getRole();
  if (!role) redirect("/login");
  if (!canOpen(role, pathname)) redirect("/forbidden");
  return role;
}
