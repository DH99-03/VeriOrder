import Link from "next/link";
import { Icon, type IconName } from "../../components/Icon";
import type { InboxFilter } from "../../domain/inbox";
import type { PipelineStage } from "../../domain/pipeline";

const STAGE_ICON: Record<string, IconName> = { requested: "inbox", approved: "check", processing: "refresh", done: "send" };

// 접수함 맨 위: 처리 순서를 화살표 칸으로 보인다(신청 → 승인 → 처리 중 → 완료). 칸을 누르면 그 단계만 걸러 본다.
// 칸 아래 %는 전체 접수 건 중 그 단계의 비율이다. 반려는 순서 밖이라 오른쪽에 따로 둔다.
export function PipelineBar({
  stages,
  active,
  rejected,
  summary,
}: {
  stages: PipelineStage[];
  active: InboxFilter;
  rejected: number;
  summary: { need: number; today: number; total: number };
}) {
  return (
    <section aria-label="처리 단계" className="pipeline">
      <ol className="pipeline-steps">
        {stages.map((s) => (
          <li key={s.status}>
            <span className="pipeline-name">{s.label}</span>
            <Link href={`/inbox?f=${s.status}`} className="pipeline-chip" aria-current={active === s.status} aria-label={`${s.label} ${s.count}건, 전체의 ${s.pct}%`}>
              <Icon name={STAGE_ICON[s.status] ?? "inbox"} />
              <strong>{s.count}</strong>
            </Link>
            <span className="pipeline-pct">{s.pct}%</span>
          </li>
        ))}
      </ol>
      <div className="pipeline-foot">
        <p className="pipeline-summary">
          <Link href="/inbox?f=need" aria-current={active === "need"} className="need-count">
            <strong>확인 필요 {summary.need}건</strong>
          </Link>
          <span aria-hidden="true"> · </span>
          <Link href="/inbox?f=today" aria-current={active === "today"}>오늘 접수 {summary.today}건</Link>
          <span aria-hidden="true"> · </span>
          <Link href="/inbox" aria-current={active === "all"}>전체 {summary.total}건</Link>
        </p>
        <Link href="/inbox?f=rejected" className="pipeline-side" aria-current={active === "rejected"}>
          <Icon name="x" /> 반려 ({rejected})
        </Link>
      </div>
    </section>
  );
}
