// 불러오는 중: 표 행 모양의 스켈레톤. 안내 문구도 함께 둔다.
export function Skeleton() {
  return (
    <div className="content" aria-busy="true" aria-live="polite">
      <p className="muted">불러오는 중이에요…</p>
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="skel-row" aria-hidden="true">
          <div className="skel" />
          <div className="skel" />
          <div className="skel" />
          <div className="skel" />
        </div>
      ))}
    </div>
  );
}
