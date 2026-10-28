"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

// 우상단 카드, 5초 뒤 사라진다. 이동 링크가 있으면 함께 보인다.
export function Toast({ text, href, linkLabel, urgent = false }: { text: string; href?: string; linkLabel?: string; urgent?: boolean }) {
  const [visible, setVisible] = useState(true);
  useEffect(() => {
    if (urgent) return;
    const id = setTimeout(() => setVisible(false), 5000);
    return () => clearTimeout(id);
  }, [urgent]);
  if (!visible) return null;
  return (
    <div className={urgent ? "toast toast-error" : "toast"} role={urgent ? "alert" : "status"}>
      <strong>{text}</strong>
      {href && (
        <Link href={href} className="button-quiet">
          {linkLabel ?? "보기"}
        </Link>
      )}
    </div>
  );
}
