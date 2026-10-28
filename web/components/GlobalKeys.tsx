"use client";

import { useEffect } from "react";

const isTyping = (el: EventTarget | null) =>
  el instanceof HTMLElement && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT" || el.isContentEditable);

// 단일 키 단축키는 입력칸 밖에서만 작동한다. "/"는 검색, J/K는 표의 행 이동(data-row 속성을 가진 행).
export function GlobalKeys() {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (isTyping(e.target) || e.ctrlKey || e.metaKey || e.altKey) return;
      if (e.key === "/") {
        e.preventDefault();
        document.getElementById("global-search")?.focus();
        return;
      }
      if (e.key !== "j" && e.key !== "k") return;
      const rows = [...document.querySelectorAll<HTMLElement>("[data-row]")];
      if (rows.length === 0) return;
      const current = rows.findIndex((r) => r === document.activeElement || r.contains(document.activeElement));
      const next = e.key === "j" ? Math.min(rows.length - 1, current + 1) : Math.max(0, current - 1);
      rows[next]?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  return null;
}
