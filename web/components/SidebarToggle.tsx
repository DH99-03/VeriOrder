"use client";

import { useState, useSyncExternalStore } from "react";

const KEY = "veriorder-sidebar";
const subscribe = () => () => {};

// 저장된 접힘 상태를 읽는다. 서버에서는 펼침으로 본다(저장이 막혀도 동작은 한다).
const savedCollapsed = () => {
  try {
    return localStorage.getItem(KEY) === "1";
  } catch {
    return false;
  }
};

// 사이드바를 아이콘만 보이게 접는다. 접힘 상태는 이 브라우저에만 기억한다.
// shortcut: 서버가 그리는 틀에 data 속성만 바꿔서 쓴다. 접힌 채로 열면 첫 그림이 잠깐 펼쳐져 보일 수 있다. 쿠키로 서버가 알게 하면 없어진다.
export function SidebarToggle() {
  const saved = useSyncExternalStore(subscribe, savedCollapsed, () => false);
  const [choice, setChoice] = useState<boolean | null>(null);
  const collapsed = choice ?? saved;

  // 첫 그림 뒤에 저장된 상태를 틀에 반영한다(ref 콜백은 마운트 때 한 번 돈다).
  const sync = () => document.querySelector(".app-shell")?.setAttribute("data-collapsed", String(collapsed));

  const toggle = () => {
    const next = !collapsed;
    setChoice(next);
    document.querySelector(".app-shell")?.setAttribute("data-collapsed", String(next));
    try {
      localStorage.setItem(KEY, next ? "1" : "0");
    } catch {}
  };

  return (
    <button
      ref={sync}
      type="button"
      className="sidebar-toggle"
      aria-expanded={!collapsed}
      aria-label={collapsed ? "사이드바 펼치기" : "사이드바 접기"}
      title={collapsed ? "사이드바 펼치기" : "사이드바 접기"}
      onClick={toggle}
    >
      <span aria-hidden="true">{collapsed ? "»" : "«"}</span>
    </button>
  );
}
