import { redirect } from "next/navigation";
import { landingFor, ROLES, ROLE_LABEL } from "@/web/domain/access";
import { isMobileClient } from "@/web/infra/device";
import { getRole, isDevLoginEnabled } from "@/web/data/devSession";
import { signInAs } from "./actions";

export const metadata = { title: "로그인" };

export default async function LoginPage() {
  const role = await getRole();
  if (role) redirect(landingFor(role, await isMobileClient()));
  return (
    <main className="login-split">
      <section className="login-brand" aria-label="VeriOrder 소개">
        <span className="wordmark">
          <span className="veri">Veri</span>Order
        </span>
        <p>이메일로 들어온 주문을 AI가 읽고, 사람이 검증한 뒤 등록해요.</p>
        <ul>
          <li>AI가 읽은 값마다 원문 근거가 붙어요</li>
          <li>사람이 확인하고 승인해야 주문이 등록돼요</li>
          <li>승인 전에는 아무 메일도 나가지 않아요</li>
        </ul>
      </section>
      <section className="login">
        <h1>로그인</h1>
        {isDevLoginEnabled() ? (
          <form action={signInAs}>
            <p className="chip chip-test">시험 자료 · 개발용 로그인</p>
            <p className="muted">구글 로그인은 아직 연결하지 않았어요. 시험할 역할을 고르세요.</p>
            {ROLES.map((r) => (
              <button key={r} type="submit" name="role" value={r} className={r === "general" ? "button button-wide" : "button-quiet button-wide"}>
                {ROLE_LABEL[r]}으로 들어가기
              </button>
            ))}
          </form>
        ) : (
          <p>로그인이 아직 연결되지 않았어요. 관리자에게 문의하세요.</p>
        )}
      </section>
    </main>
  );
}
