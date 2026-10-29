import Link from "next/link";
import { Icon, type IconName } from "../../components/Icon";

export type PipelineStageView = { label: string; count: number; pct: number; icon: IconName; href: string; current: boolean };
export type SummaryLink = { label: string; href: string; current: boolean; alert?: boolean };

// 화면 맨 위: 처리 순서를 화살표 칸으로 보인다. 칸을 누르면 그 단계만 걸러 본다. 칸 아래 %는 전체 중 그 단계의 비율이다.
// 아래 줄은 필터 탭(알약 모양)이다. 눌리는 것이 보이도록 테두리를 두고, 선택된 탭은 색을 채우고 체크 표시를 붙인다(색만으로 구분하지 않는다).
// 순서 밖인 것(반려)은 오른쪽에 같은 모양의 탭으로 둔다. 개수는 모두 "N건"으로 쓴다. 접수함·보낼 메일함·주문이 같이 쓴다.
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
              <span className="pipeline-count">
                <strong>{s.count}</strong>
                <span className="pipeline-unit">건</span>
              </span>
            </Link>
            <span className="pipeline-pct">{s.pct}%</span>
          </li>
        ))}
      </ol>
      <div className="pipeline-foot">
        <ul className="pipeline-tabs" aria-label="목록 걸러 보기">
          {summary.map((item) => (
            <li key={item.label}>
              <Link href={item.href} aria-current={item.current} className={item.alert ? "pipeline-tab pipeline-tab-alert" : "pipeline-tab"}>
                {item.current && <Icon name="check" />}
                {item.label}
              </Link>
            </li>
          ))}
          {side && (
            <li>
              <Link href={side.href} aria-current={side.current} className="pipeline-tab">
                {side.current ? <Icon name="check" /> : <Icon name="x" />}
                {side.label} {side.count}건
              </Link>
            </li>
          )}
        </ul>
      </div>
    </section>
  );
}
