"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { draggedWidth, isDrag, settleSidebar } from "../domain/sidebar";

const SIDEBAR_REM = 11;

// 왼쪽 가장자리의 얇은 손잡이. 오른쪽으로 끌면 사이드바가 따라 나오고(본문은 옆으로 밀림), 열린 채 왼쪽으로 끌거나 누르면 닫힌다.
// 끌지 못하는 사람을 위해 누르기(클릭)와 Tab으로 이동해 Enter·Space로도 열고 닫을 수 있다. Esc로도 닫힌다.
// 상태는 .app-shell의 data-sidebar 속성과 --sidebar-width 변수로 CSS가 읽는다(서버가 그린 틀을 직접 바꿔 쓴다).
// 폰 폭(767px 이하)에서는 하단 탭을 쓰므로 CSS로 이 손잡이를 숨긴다.
export function SidebarHandle() {
  const [open, setOpen] = useState(false);
  const drag = useRef<{ startX: number; startWidth: number; moved: boolean } | null>(null);
  const suppressClick = useRef(false);

  const shell = () => document.querySelector<HTMLElement>(".app-shell");
  const maxWidth = () => parseFloat(getComputedStyle(document.documentElement).fontSize) * SIDEBAR_REM;

  const settle = useCallback((next: boolean) => {
    const el = document.querySelector<HTMLElement>(".app-shell");
    if (el) {
      el.dataset.sidebar = next ? "open" : "closed";
      delete el.dataset.dragging;
      el.style.removeProperty("--sidebar-width");
    }
    setOpen(next);
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && settle(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, settle]);

  function onPointerDown(e: React.PointerEvent<HTMLButtonElement>) {
    const sidebar = document.getElementById("sidebar");
    drag.current = { startX: e.clientX, startWidth: sidebar ? sidebar.getBoundingClientRect().width : 0, moved: false };
    e.currentTarget.setPointerCapture(e.pointerId);
  }

  function onPointerMove(e: React.PointerEvent<HTMLButtonElement>) {
    const d = drag.current;
    const el = shell();
    if (!d || !el) return;
    const dx = e.clientX - d.startX;
    if (!d.moved && !isDrag(dx)) return;
    d.moved = true;
    el.dataset.dragging = "true";
    el.style.setProperty("--sidebar-width", `${draggedWidth(d.startWidth, dx, maxWidth())}px`);
  }

  function onPointerUp(e: React.PointerEvent<HTMLButtonElement>) {
    const d = drag.current;
    drag.current = null;
    if (!d?.moved) return;
    suppressClick.current = true; // 끈 뒤에 따라오는 클릭은 열고 닫기로 쓰지 않는다
    const el = shell();
    const dx = e.clientX - d.startX;
    settle(settleSidebar(draggedWidth(d.startWidth, dx, maxWidth()), maxWidth()));
    if (el) delete el.dataset.dragging;
  }

  return (
    <button
      type="button"
      className="sidebar-handle"
      aria-label={open ? "사이드바 닫기" : "사이드바 열기"}
      aria-expanded={open}
      aria-controls="sidebar"
      title="끌거나 눌러서 사이드바 열기·닫기"
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={onPointerUp}
      onPointerCancel={() => {
        drag.current = null;
        settle(open);
      }}
      onClick={() => {
        if (suppressClick.current) {
          suppressClick.current = false;
          return;
        }
        settle(!open);
      }}
    >
      <span aria-hidden="true" className="sidebar-grip" />
    </button>
  );
}
