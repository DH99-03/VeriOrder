import { redirect } from "next/navigation";
import { firstScreen, ROLES, ROLE_LABEL } from "@/web/domain/access";
import { getRole, isDevLoginEnabled } from "@/web/data/devSession";
import { signInAs } from "./actions";

export const metadata = { title: "로그인" };

export default async function LoginPage() {
  const role = await getRole();
  if (role) redirect(firstScreen(role));
  return (
    <main className="login">
      <h1>주문 메일 처리</h1>
      {isDevLoginEnabled() ? (
        <form action={signInAs}>
          <p className="chip chip-test">시험 자료 · 개발용 로그인</p>
          <p className="muted">구글 로그인은 아직 연결하지 않았습니다. 시험할 역할을 고르세요.</p>
          {ROLES.map((r) => (
            <button key={r} type="submit" name="role" value={r} className="button">
              {ROLE_LABEL[r]}으로 들어가기
            </button>
          ))}
        </form>
      ) : (
        <p>로그인이 아직 연결되지 않았습니다. 관리자에게 문의하세요.</p>
      )}
    </main>
  );
}
