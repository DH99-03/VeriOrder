type Summary = { todayCount: number; needsReview: number; pendingApproval: number };

export function SummaryBar({ summary }: { summary: Summary }) {
  const cells = [
    ["오늘 접수", summary.todayCount],
    ["확인 필요", summary.needsReview],
    ["승인 대기", summary.pendingApproval],
  ] as const;
  return (
    <dl className="summary" aria-label="오늘 요약 (내 접수함 기준)">
      {cells.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}건</dd>
        </div>
      ))}
    </dl>
  );
}
