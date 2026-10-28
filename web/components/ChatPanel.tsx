"use client";

import { useEffect, useState } from "react";

// 우측 슬라이드 패널(챗봇). 화면을 옮겨도 열린 상태를 유지한다(레이아웃에 있어 다시 만들어지지 않는다).
// shortcut: 챗봇 서버(한솔 조각 13·15)와 연결하기 전이라 답은 나오지 않고 자리와 규칙만 보인다.
export function ChatPanel() {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    document.body.classList.toggle("chat-open", open);
    if (!open) return;
    const close = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", close);
    return () => {
      window.removeEventListener("keydown", close);
      document.body.classList.remove("chat-open");
    };
  }, [open]);

  return (
    <>
      <button type="button" className="button-quiet" aria-expanded={open} aria-controls="chat-panel" onClick={() => setOpen((v) => !v)}>
        질문하기
      </button>
      {open && (
        <aside id="chat-panel" className="drawer" aria-label="챗봇">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong>질문하기</strong>
            <button type="button" className="button-quiet" onClick={() => setOpen(false)}>닫기 (Esc)</button>
          </div>
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
            {["지난 단가", "최근 주문", "연락처(메일 주소)"].map((label) => (
              <button key={label} type="button" className="button-quiet" aria-disabled="true">
                {label}
              </button>
            ))}
          </div>
          <p className="notice">챗봇은 아직 연결되지 않았어요. 연결되면 저장된 값과 근거 메일 링크로 답해요. (시험 자료)</p>
          <p className="muted">조회와 초안만 해요. 등록·발송·수정은 하지 못하고, 근거가 없으면 &ldquo;확인할 수 없어요&rdquo;라고 답해요. 대화는 저장되지 않아요.</p>
          <div className="field">
            <label htmlFor="chat-input">질문을 입력하세요</label>
            <input id="chat-input" disabled />
          </div>
        </aside>
      )}
    </>
  );
}
