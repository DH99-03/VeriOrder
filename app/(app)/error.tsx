"use client";

// 화면을 불러오지 못했을 때: 문구 하나와 행동 하나만 보인다.
export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <section className="empty">
      <strong className="notice-error" style={{ background: "transparent" }}>화면을 불러오지 못했어요</strong>
      <p>잠시 뒤 다시 시도해 주세요.</p>
      <button type="button" className="button" onClick={reset}>
        다시 시도
      </button>
    </section>
  );
}
