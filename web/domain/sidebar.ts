// 사이드바 끌어서 열기·닫기의 순수 규칙. 화면(SidebarHandle)은 마우스·터치 위치를 이 함수에 넣어 폭과 열림 여부를 정한다.

// 이 거리(px)보다 적게 움직이면 끈 것이 아니라 누른 것(클릭)으로 본다.
export const DRAG_THRESHOLD = 4;
// 놓았을 때 이 비율 이상 펼쳐져 있으면 열린 채로, 아니면 닫는다.
export const OPEN_RATIO = 0.4;

// 끄는 동안 사이드바 폭은 0과 최대 폭 사이로만 움직인다.
export const clampSidebar = (width: number, max: number) => Math.min(max, Math.max(0, width));

export const isDrag = (dx: number) => Math.abs(dx) > DRAG_THRESHOLD;

// 손을 놓은 자리에서 열림 여부를 정한다.
export const settleSidebar = (width: number, max: number) => clampSidebar(width, max) >= max * OPEN_RATIO;

// 마우스를 왼쪽 가장자리에 잠깐 대면 사이드바를 엿보기로 연다. 지나가기만 한 커서로 열리지 않게 이만큼(ms) 머물러야 한다.
export const PEEK_OPEN_DELAY = 150;
// 엿보기로 연 사이드바는 커서가 사이드바 오른쪽 끝에서 이만큼(px) 넘게 벗어나면 닫는다. 경계에서 떨리지 않게 여유를 둔다.
export const PEEK_LEAVE_MARGIN = 24;
export const PEEK_CLOSE_DELAY = 300;
export const leftPeek = (pointerX: number, sidebarRight: number) => pointerX > sidebarRight + PEEK_LEAVE_MARGIN;

// 사이드바는 세 상태다. closed는 숨김, peek은 마우스를 대서 본문 위에 겹쳐 잠깐 보이는 것(본문이 밀리지 않는다), pinned는 고정(본문이 옆으로 밀린다).
export type SidebarMode = "closed" | "peek" | "pinned";
// hover: 손잡이에 마우스를 댐 / leave: 커서가 사이드바에서 멀어짐 / pin: 고정 버튼 / handle: 손잡이를 누름 / escape: Esc
export type SidebarEvent = "hover" | "leave" | "pin" | "handle" | "escape";

export function nextSidebarMode(mode: SidebarMode, event: SidebarEvent): SidebarMode {
  switch (event) {
    case "hover":
      return mode === "closed" ? "peek" : mode;
    case "leave":
      return mode === "peek" ? "closed" : mode; // 고정된 사이드바는 커서가 멀어져도 그대로다
    case "pin":
      return mode === "pinned" ? "peek" : "pinned"; // 고정을 풀 때 커서는 아직 사이드바 위라서 엿보기로 남았다가 멀어지면 닫힌다
    case "handle":
      return mode === "pinned" ? "closed" : "pinned"; // 닫힘이나 엿보기에서 누르면 고정, 고정에서 누르면 닫힘
    case "escape":
      return "closed";
  }
}

// 끌기 시작 폭(열려 있으면 최대 폭, 닫혀 있으면 0)에 움직인 거리를 더한 폭.
export const draggedWidth = (startWidth: number, dx: number, max: number) => clampSidebar(startWidth + dx, max);
