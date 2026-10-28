"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Icon, type IconName } from "./Icon";

type Item = { path: string; label: string; badge?: number };

const ICONS: Record<string, IconName> = {
  "/home": "home",
  "/inbox": "inbox",
  "/approvals": "send",
  "/orders": "box",
  "/analysis": "chart",
  "/settings": "settings",
  "/admin": "shield",
};

export function Nav({ items }: { items: Item[] }) {
  const pathname = usePathname();
  return (
    <nav aria-label="주 메뉴" className="nav">
      {items.map((item) => {
        const current = pathname === item.path || pathname.startsWith(`${item.path}/`);
        return (
          <Link key={item.path} href={item.path} title={item.label} aria-current={current ? "page" : undefined}>
            <Icon name={ICONS[item.path] ?? "inbox"} />
            <span className="nav-label">{item.label}</span>
            {item.badge !== undefined && item.badge > 0 && (
              <span className="badge-count" aria-label={`대기 ${item.badge}건`}>
                {item.badge}
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}
