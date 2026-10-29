"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";
import { draggedWidth, isDrag, leftPeek, nextSidebarMode, PEEK_CLOSE_DELAY, PEEK_OPEN_DELAY, settleSidebar, type SidebarEvent, type SidebarMode } from "../domain/sidebar";
import { Icon } from "./Icon";

const SIDEBAR_REM = 11;

// 왼쪽 가장자리의 얇은 손잡이와 사이드바 맨 위의 "고정" 버튼. 사이드바는 세 상태다(규칙은 domain/sidebar.ts).
// 닫힘: 숨김. 엿보기: 손잡이에 마우스를 대면 본문 위에 겹쳐 보이고(본문은 밀리지 않는다) 커서가 멀어지면 닫힌다.
// 고정: "고정" 버튼이나 손잡이를 누르면 열린 채로 남고 본문이 옆으로 밀린다. 오른쪽으로 끌어서도 열 수 있다.
// 끌지 못하는 사람을 위해 손잡이는 Tab으로 이동해 Enter·Space로도 쓸 수 있다. Esc로 닫는다.
// 상태는 .app-shell의 data-sidebar 속성(closed, peek, open=고정)과 --sidebar-width 변수로 CSS가 읽는다(서버가 그린 틀을 직접 바꿔 쓴다).
// 폰 폭(767px 이하)에서는 하단 탭을 쓰므로 CSS로 손잡이와 고정 버튼을 숨긴다.
export function SidebarHandle() {
  const [mode, setMode] = useState<SidebarMode>("closed");
  const drag = useRef<{ startX: number; startWidth: number; moved: boolean } | null>(null);
  const suppressClick = useRef(false);
  const openTimer = useRef<number | undefined>(undefined);

  const shell = () => document.querySelector<HTMLElement>(".app-shell");
  const maxWidth = () => parseFloat(getComputedStyle(document.documentElement).fontSize) * SIDEBAR_REM;
  const send = useCallback((event: SidebarEvent) => setMode((current) => nextSidebarMode(current, event)), []);

  // 고정 버튼을 넣을 사이드바 요소. 서버에서는 없고 브라우저에서 그려질 때 찾는다(바뀌지 않는 값이라 구독할 것은 없다).
  const host = useSyncExternalStore(
    () => () => {},
    () => document.getElementById("sidebar"),
    () => null,
  );

  useEffect(() => {
    const el = document.querySelector<HTMLElement>(".app-shell");
    if (el) el.dataset.sidebar = mode === "pinned" ? "open" : mode;
  }, [mode]);

  // 엿보기일 때만: 커서가 사이드바에서 멀어지면 잠시 뒤 닫는다(돌아오면 취소).
  useEffect(() => {
    if (mode !== "peek") return;
    let closeTimer: number | undefined;
    const onMove = (e: PointerEvent) => {
      const right = document.getElementById("sidebar")?.getBoundingClientRect().right ?? 0;
      if (!leftPeek(e.clientX, right)) {
        window.clearTimeout(closeTimer);
        closeTimer = undefined;
        return;
      }
      if (closeTimer === undefined) closeTimer = window.setTimeout(() => send("leave"), PEEK_CLOSE_DELAY);
    };
    window.addEventListener("pointermove", onMove);
    return () => {
      window.removeEventListener("pointermove", onMove);
      window.clearTimeout(closeTimer);
    };
  }, [mode, send]);

  useEffect(() => {
    if (mode === "closed") return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && send("escape");
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mode, send]);

  // 끌기가 끝난 자리에서 열림(고정) 여부를 정한다.
  const settleDrag = useCallback((pinned: boolean) => {
    const el = document.querySelector<HTMLElement>(".app-shell");
    if (el) {
      delete el.dataset.dragging;
      el.style.removeProperty("--sidebar-width");
    }
    setMode(pinned ? "pinned" : "closed");
  }, []);

  function onPointerEnter(e: React.PointerEvent<HTMLButtonElement>) {
    if (e.pointerType !== "mouse" || mode !== "closed") return; // 터치는 손가락이 닿는 순간이 곧 누르기라 엿보기를 쓰지 않는다
    openTimer.current = window.setTimeout(() => send("hover"), PEEK_OPEN_DELAY);
  }

  function onPointerDown(e: React.PointerEvent<HTMLButtonElement>) {
    window.clearTimeout(openTimer.current);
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
    settleDrag(settleSidebar(draggedWidth(d.startWidth, e.clientX - d.startX, maxWidth()), maxWidth()));
  }

  const pinned = mode === "pinned";
  return (
    <>
      <button
        type="button"
        className="sidebar-handle"
        aria-label={pinned ? "사이드바 닫기" : "사이드바 고정"}
        aria-expanded={mode !== "closed"}
        aria-controls="sidebar"
        title="마우스를 대면 사이드바가 보이고, 누르면 고정돼요"
        onPointerEnter={onPointerEnter}
        onPointerLeave={() => window.clearTimeout(openTimer.current)}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={() => {
          drag.current = null;
          settleDrag(pinned);
        }}
        onClick={() => {
          if (suppressClick.current) {
            suppressClick.current = false;
            return;
          }
          send("handle");
        }}
      >
        <span aria-hidden="true" className="sidebar-grip" />
      </button>
      {host &&
        createPortal(
          <button type="button" className="sidebar-pin" aria-pressed={pinned} onClick={() => send("pin")}>
            <Icon name={pinned ? "check" : "pin"} />
            {pinned ? "고정됨 · 누르면 해제" : "사이드바 고정"}
          </button>,
          host,
        )}
    </>
  );
}
