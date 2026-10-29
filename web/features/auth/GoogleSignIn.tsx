"use client";

import { useState } from "react";
import { createSupabaseBrowser } from "../../infra/supabaseBrowser";

// 구글로 로그인(앱에 들어오는 일). Gmail을 읽는 권한은 여기서 받지 않고 따로 받는다(gmail-connect.md 1장).
export function GoogleSignIn() {
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState(false);

  async function start() {
    const supabase = createSupabaseBrowser();
    if (!supabase) {
      setProblem("로그인이 아직 연결되지 않았어요. 관리자에게 문의하세요.");
      return;
    }
    setBusy(true);
    setProblem("");
    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      // 구글에 로그인된 계정이 있으면 묻지 않고 바로 들어가 버려서, 로그아웃해도 같은 계정으로 되돌아오고 다른 계정으로 바꿀 수 없었다. 항상 계정을 고르게 한다.
      options: { redirectTo: `${window.location.origin}/auth/callback`, queryParams: { prompt: "select_account" } },
    });
    if (error) {
      setBusy(false);
      setProblem("구글 로그인을 시작하지 못했어요. 잠시 뒤 다시 시도해 주세요.");
    }
  }

  return (
    <div>
      <button type="button" className="button button-wide" onClick={start} disabled={busy}>
        {busy ? "구글로 이동하는 중…" : "Google로 로그인"}
      </button>
      {problem && (
        <p role="alert" className="notice notice-error">
          {problem}
        </p>
      )}
    </div>
  );
}
