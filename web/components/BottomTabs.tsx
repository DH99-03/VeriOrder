"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { TabItem } from "../domain/access";
import { Icon } from "./Icon";

// 폰 폭(767px 이하)의 하단 탭. 넓은 화면에서는 CSS로 숨기고 사이드바를 쓴다.
// 대기 수는 점 숫자로 붙이고, 현재 화면 탭은 글자와 색으로 같이 구분한다(색에만 의존하지 않음).
export function BottomTabs({ tabs, badges }: { tabs: TabItem[]; badges: Record<string, number | undefined> }) {
  const pathname = usePathname();
  return (
    <nav className="bottom-tabs" aria-label="앱 메뉴">
      {tabs.map((tab) => {
        const current = pathname === tab.path || pathname.startsWith(`${tab.path}/`);
        const badge = badges[tab.path];
        return (
          <Link key={tab.path} href={tab.path} aria-current={current ? "page" : undefined}>
            <span className="tab-icon">
              <Icon name={tab.icon} />
              {badge ? (
                <span className="tab-badge" aria-label={`대기 ${badge}건`}>
                  {badge}
                </span>
              ) : null}
            </span>
            <span>{tab.label}</span>
          </Link>
        );
      })}
    </nav>
  );
}
