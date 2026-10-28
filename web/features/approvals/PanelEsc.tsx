"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

// 옆 창이 열려 있을 때 Esc로 닫는다. 입력칸에 글을 쓰는 중에는 닫지 않는다.
export function PanelEsc({ closeHref = "/approvals" }: { closeHref?: string }) {
  const router = useRouter();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement;
      if (e.key === "Escape" && !el.closest("input,textarea,select")) router.replace(closeHref, { scroll: false });
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [router, closeHref]);
  return null;
}
