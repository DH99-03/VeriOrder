import Link from "next/link";
import { redirect } from "next/navigation";
import { landingFor, type Role } from "@/web/domain/access";
import { isMobileClient } from "@/web/infra/device";
import { isDevLoginEnabled } from "@/web/data/devSession";
import { getRole } from "@/web/data/session";
import { GoogleSignIn } from "@/web/features/auth/GoogleSignIn";
import { supabaseEnv } from "@/web/infra/supabase";
import { signInAs } from "./actions";
import "../styles/login.css";
import "../styles/privacy.css";

// 시연용 임시 버튼은 일반 하나만 둔다.
const DEMO_ROLES: Role[] = ["general"];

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
    <>
      <svg width="0" height="0" aria-hidden="true" focusable="false">
        <defs>
          <filter id="login-goo">
            <feGaussianBlur in="SourceGraphic" stdDeviation="14" result="blur" />
            <feColorMatrix in="blur" mode="matrix" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 20 -9" />
          </filter>
        </defs>
      </svg>
      <div className="login-bg" aria-hidden="true">
        <span style={{ "--d": "280px", "--x": "4%", "--y": "8%", "--dx": "38vw", "--dy": "14vh", "--t": "41s", "--c": "#dfe5ee", animationDelay: "-0s" } as React.CSSProperties} />
        <span style={{ "--d": "200px", "--x": "30%", "--y": "62%", "--dx": "-14vw", "--dy": "-20vh", "--t": "33s", "--c": "#f5e6d8", animationDelay: "-5s" } as React.CSSProperties} />
        <span style={{ "--d": "150px", "--x": "58%", "--y": "12%", "--dx": "-26vw", "--dy": "18vh", "--t": "27s", "--c": "#e6eaf2", animationDelay: "-10s" } as React.CSSProperties} />
        <span style={{ "--d": "260px", "--x": "72%", "--y": "58%", "--dx": "-30vw", "--dy": "-16vh", "--t": "37s", "--c": "#f7f7f6", animationDelay: "-15s" } as React.CSSProperties} />
        <span style={{ "--d": "110px", "--x": "14%", "--y": "72%", "--dx": "26vw", "--dy": "-10vh", "--t": "23s", "--c": "#dde4ee", animationDelay: "-20s" } as React.CSSProperties} />
        <span style={{ "--d": "90px", "--x": "86%", "--y": "20%", "--dx": "-18vw", "--dy": "24vh", "--t": "21s", "--c": "#f3e4d5", animationDelay: "-4s" } as React.CSSProperties} />
        <span style={{ "--d": "64px", "--x": "48%", "--y": "40%", "--dx": "16vw", "--dy": "-24vh", "--t": "19s", "--c": "#eef1f6", animationDelay: "-11s" } as React.CSSProperties} />
        <span style={{ "--d": "56px", "--x": "66%", "--y": "84%", "--dx": "-22vw", "--dy": "-30vh", "--t": "25s", "--c": "#f6e9dc", animationDelay: "-10s" } as React.CSSProperties} />
      </div>
    <main className="login-split">
      <section className="login-brand" aria-label="VeriOrder 소개">
        <span className="wordmark">
          <span className="veri">Veri</span>Order
        </span>
        <p>이메일로 들어온 주문을 AI가 읽고, 사람이 검증한 뒤 등록해요.</p>
        <ul>
          <li>AI가 읽은 값마다 원문 근거가 붙어요</li>
          <li>사람이 확인하고 승인해야 주문이 등록돼요</li>
          <li>보내기 전에는 아무 메일도 나가지 않아요</li>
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
            <p className="muted">개발·시연용이에요. 실제 로그인은 위의 Google 로그인이에요.</p>
            {DEMO_ROLES.map((r) => (
              <button key={r} type="submit" name="role" value={r} className={r === "general" && !googleReady ? "button button-wide" : "button-quiet button-wide"}>
                임시용 로그인
              </button>
            ))}
          </form>
        )}
        {!googleReady && !isDevLoginEnabled() && <p>로그인이 아직 연결되지 않았어요. 관리자에게 문의하세요.</p>}
        <p className="login-legal">
          <Link href="/privacy">개인정보처리방침</Link>
        </p>
      </section>
    </main>
    </>
  );
}
