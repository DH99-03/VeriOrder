import Link from "next/link";
import { Icon, type IconName } from "@/web/components/Icon";
import { loadInbox } from "@/web/data/inboxSource";
import { getRole } from "@/web/data/session";
import { menuFor, ROLE_LABEL, tabsFor } from "@/web/domain/access";
import { requireAccess } from "@/web/features/auth/guard";
import { signOut } from "../../login/actions";

export const metadata = { title: "더보기" };

const ICONS: Record<string, IconName> = { "/analysis": "chart", "/settings": "settings", "/admin": "shield", "/orders": "box" };

// 더보기(폰 하단 탭의 마지막 칸): 탭에 없는 메뉴, 앱 화면 시연, 로그아웃. 모든 역할이 연다.
export default async function Page() {
  await requireAccess("/more");
  const role = await getRole();
  if (!role) return null;
  const { testData } = await loadInbox(); // 레이아웃이 이미 읽은 값(cache)이라 다시 묻지 않는다
  const inTabs = new Set(tabsFor(role).map((t) => t.path));
  const rest = menuFor(role).filter((m) => !inTabs.has(m.path));
  return (
    <section>
      <h1>더보기</h1>
      <p className="muted">{ROLE_LABEL[role]}으로 로그인했어요.{testData && " (시험 자료)"}</p>
      <ul className="more-list card">
        {rest.map((m) => (
          <li key={m.path}>
            <Link href={m.path}>
              <Icon name={ICONS[m.path] ?? "inbox"} />
              {m.label}
              <Icon name="arrow" />
            </Link>
          </li>
        ))}
        {role === "general" && (
          <li>
            <Link href="/app-demo">
              <Icon name="chat" />
              앱 화면 시연(폰 틀)
              <Icon name="arrow" />
            </Link>
          </li>
        )}
        <li>
          <form action={signOut}>
            <button type="submit" className="more-logout">
              <Icon name="logout" />
              로그아웃
            </button>
          </form>
        </li>
      </ul>
    </section>
  );
}
