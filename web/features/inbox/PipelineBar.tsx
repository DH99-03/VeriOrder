import Link from "next/link";
import { Icon, type IconName } from "../../components/Icon";

export type PipelineStageView = { label: string; count: number; pct: number; icon: IconName; href: string; current: boolean };
export type SummaryLink = { label: string; href: string; current: boolean; alert?: boolean };

// 화면 맨 위: 처리 순서를 화살표 칸으로 보인다. 칸을 누르면 그 단계만 걸러 본다. 칸 아래 %는 전체 중 그 단계의 비율이다.
// 순서 밖인 것(반려)은 오른쪽에 따로 둔다. 접수함·승인 대기함이 같이 쓴다.
export function PipelineBar({
  label,
  stages,
  summary,
  side,
}: {
  label: string;
  stages: PipelineStageView[];
  summary: SummaryLink[];
  side?: SummaryLink & { count: number };
}) {
  return (
    <section aria-label={label} className="pipeline">
      <ol className="pipeline-steps" style={{ gridTemplateColumns: `repeat(${stages.length}, minmax(0, 1fr))` }}>
        {stages.map((s) => (
          <li key={s.label}>
            <span className="pipeline-name">{s.label}</span>
            <Link href={s.href} className="pipeline-chip" aria-current={s.current} aria-label={`${s.label} ${s.count}건, 전체의 ${s.pct}%`}>
              <Icon name={s.icon} />
              <strong>{s.count}</strong>
            </Link>
            <span className="pipeline-pct">{s.pct}%</span>
          </li>
        ))}
      </ol>
      <div className="pipeline-foot">
        <p className="pipeline-summary">
          {summary.map((item, index) => (
            <span key={item.label}>
              {index > 0 && <span aria-hidden="true"> · </span>}
              <Link href={item.href} aria-current={item.current} className={item.alert ? "need-count" : undefined}>
                {item.alert ? <strong>{item.label}</strong> : item.label}
              </Link>
            </span>
          ))}
        </p>
        {side && (
          <Link href={side.href} className="pipeline-side" aria-current={side.current}>
            <Icon name="x" /> {side.label} ({side.count})
          </Link>
        )}
      </div>
    </section>
  );
}
