import { redirect } from "next/navigation";
import { menuFor, ROLE_LABEL } from "@/web/domain/access";
import { getRole } from "@/web/data/devSession";
import { Nav } from "@/web/components/Nav";
import { signOut } from "../login/actions";

export default async function AppLayout({ children }: LayoutProps<"/">) {
  const role = await getRole();
  if (!role) redirect("/login");
  const items = menuFor(role).map(({ path, label }) => ({ path, label }));
  return (
    <div className="shell">
      <a className="skip" href="#main">본문으로 건너뛰기</a>
      <header className="sidebar">
        <p className="brand">주문 메일 처리</p>
        <Nav items={items} />
        <div className="account">
          <span className="chip">{ROLE_LABEL[role]}</span>
          <span className="chip chip-test">시험 자료</span>
          <form action={signOut}>
            <button type="submit" className="button-quiet">로그아웃</button>
          </form>
        </div>
      </header>
      <main id="main" className="content">{children}</main>
    </div>
  );
}
