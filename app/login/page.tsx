import { redirect } from "next/navigation";
import { landingFor, ROLE_LABEL, type Role } from "@/web/domain/access";
import { isMobileClient } from "@/web/infra/device";
import { isDevLoginEnabled } from "@/web/data/devSession";
import { getRole } from "@/web/data/session";
import { GoogleSignIn } from "@/web/features/auth/GoogleSignIn";
import { supabaseEnv } from "@/web/infra/supabase";
import { signInAs } from "./actions";

// 시연용 임시 버튼은 일반·관리자 둘만 둔다(경영 계정은 개발에서 직접 쿠키로 확인).
const DEMO_ROLES: Role[] = ["general", "admin"];

export const metadata = { title: "로그인" };

// 주소의 e= 값은 코드로만 받고, 화면에는 정해 둔 문구만 보인다(주소에 실린 글자를 그대로 보이지 않는다).
const PROBLEMS: Record<string, string> = {
  denied: "구글 로그인을 취소했어요. 다시 시도해 주세요.",
  failed: "로그인을 마치지 못했어요. 잠시 뒤 다시 시도해 주세요.",
  off: "로그인이 아직 연결되지 않았어요. 관리자에게 문의하세요.",
};

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  const { e } = await searchParams;
  const problem = typeof e === "string" ? PROBLEMS[e] : undefined;
  const googleReady = supabaseEnv() !== null;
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
        {problem && (
          <p role="alert" className="notice notice-error">
            {problem}
          </p>
        )}
        {googleReady && <GoogleSignIn />}
        {isDevLoginEnabled() && (
          <form action={signInAs}>
            <p className="chip chip-test">시험 자료 · 개발용 로그인</p>
            <p className="muted">개발·시연용이에요. 실제 로그인은 위의 Google 로그인이에요. 시험할 역할을 고르세요.</p>
            {DEMO_ROLES.map((r) => (
              <button key={r} type="submit" name="role" value={r} className={r === "general" && !googleReady ? "button button-wide" : "button-quiet button-wide"}>
                {ROLE_LABEL[r]}으로 들어가기
              </button>
            ))}
          </form>
        )}
        {!googleReady && !isDevLoginEnabled() && <p>로그인이 아직 연결되지 않았어요. 관리자에게 문의하세요.</p>}
      </section>
    </main>
  );
}
