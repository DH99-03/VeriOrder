import Link from "next/link";
import type { SummaryLink } from "./PipelineBar";

// 목록 윗줄: 자주 쓰는 걸러 보기 탭 3개를 크게, 나머지 단계(승인·처리 중·완료·반려)와 오늘 접수는 작은 줄에 둔다.
// 숫자는 화면에는 글자로만 보이고 읽어 주는 이름에는 "건"을 붙인다. 선택된 탭은 굵은 글자와 밑줄로 구분한다(색에만 의존하지 않음).
function TabList({ items, className }: { items: SummaryLink[]; className: string }) {
  return (
    <ul className={className}>
      {items.map((item) => (
        <li key={item.label}>
          <Link href={item.href} aria-current={item.current ? "true" : undefined} aria-label={`${item.label}건`} className={item.alert ? "tab-alert" : undefined}>
            {item.label}
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function InboxTabs({ main, more }: { main: SummaryLink[]; more: SummaryLink[] }) {
  return (
    <nav className="list-tabs" aria-label="목록 걸러 보기">
      <TabList items={main} className="list-tabs-main" />
      <TabList items={more} className="list-tabs-more" />
    </nav>
  );
}
