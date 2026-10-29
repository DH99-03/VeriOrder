"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { draggedWidth, isDrag, leftPeek, PEEK_CLOSE_DELAY, PEEK_OPEN_DELAY, settleSidebar } from "../domain/sidebar";

const SIDEBAR_REM = 11;

// 왼쪽 가장자리의 얇은 손잡이. 오른쪽으로 끌면 사이드바가 따라 나오고(본문은 옆으로 밀림), 열린 채 왼쪽으로 끌거나 누르면 닫힌다.
// 끌지 못하는 사람을 위해 누르기(클릭)와 Tab으로 이동해 Enter·Space로도 열고 닫을 수 있다. Esc로도 닫힌다.
// 마우스를 손잡이에 잠깐 대면 엿보기로 열리고, 커서가 사이드바 밖으로 멀어지면 다시 닫힌다. 엿보는 중에 누르면 열린 채로 고정된다.
// 상태는 .app-shell의 data-sidebar 속성과 --sidebar-width 변수로 CSS가 읽는다(서버가 그린 틀을 직접 바꿔 쓴다).
// 폰 폭(767px 이하)에서는 하단 탭을 쓰므로 CSS로 이 손잡이를 숨긴다.
export function SidebarHandle() {
  const [open, setOpen] = useState(false);
  const drag = useRef<{ startX: number; startWidth: number; moved: boolean } | null>(null);
  const suppressClick = useRef(false);
  const [peek, setPeek] = useState(false);
  const peekTimer = useRef<number | undefined>(undefined);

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
    setPeek(false);
    window.clearTimeout(peekTimer.current);
  }, []);

  // 엿보기로 열렸을 때만: 커서가 사이드바에서 멀어지면 잠시 뒤 닫는다(돌아오면 취소).
  useEffect(() => {
    if (!peek) return;
    let closeTimer: number | undefined;
    const onMove = (e: PointerEvent) => {
      const right = document.getElementById("sidebar")?.getBoundingClientRect().right ?? 0;
      if (!leftPeek(e.clientX, right)) {
        window.clearTimeout(closeTimer);
        closeTimer = undefined;
        return;
      }
      if (closeTimer === undefined) closeTimer = window.setTimeout(() => settle(false), PEEK_CLOSE_DELAY);
    };
    window.addEventListener("pointermove", onMove);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.clearTimeout(closeTimer);
    };
  }, [peek, settle]);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && settle(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, settle]);

  function onPointerEnter(e: React.PointerEvent<HTMLButtonElement>) {
    if (e.pointerType !== "mouse" || open) return; // 터치는 손가락이 닿는 순간이 곧 누르기라 엿보기를 쓰지 않는다
    peekTimer.current = window.setTimeout(() => {
      settle(true);
      setPeek(true);
    }, PEEK_OPEN_DELAY);
  }

  function onPointerDown(e: React.PointerEvent<HTMLButtonElement>) {
    window.clearTimeout(peekTimer.current);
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
      onPointerEnter={onPointerEnter}
      onPointerLeave={() => window.clearTimeout(peekTimer.current)}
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
        if (peek) return setPeek(false); // 엿보는 중에 누르면 닫지 않고 열린 채로 고정한다
        settle(!open);
      }}
    >
      <span aria-hidden="true" className="sidebar-grip" />
    </button>
  );
}
