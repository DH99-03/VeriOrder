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

// 끌기 시작 폭(열려 있으면 최대 폭, 닫혀 있으면 0)에 움직인 거리를 더한 폭.
export const draggedWidth = (startWidth: number, dx: number, max: number) => clampSidebar(startWidth + dx, max);
