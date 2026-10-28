"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

type Item = { path: string; label: string };

export function Nav({ items }: { items: Item[] }) {
  const pathname = usePathname();
  return (
    <nav aria-label="주 메뉴" className="nav">
      {items.map((item) => {
        const current = pathname === item.path || pathname.startsWith(`${item.path}/`);
        return (
          <Link key={item.path} href={item.path} aria-current={current ? "page" : undefined}>
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
