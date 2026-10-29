import assert from "node:assert/strict";
import { test } from "node:test";
import { clampSidebar, draggedWidth, isDrag, leftPeek, nextSidebarMode, PEEK_LEAVE_MARGIN, settleSidebar } from "./sidebar.ts";

const MAX = 240;

test("폭은 0과 최대 폭 사이로만 움직인다", () => {
  assert.equal(clampSidebar(-30, MAX), 0);
  assert.equal(clampSidebar(100, MAX), 100);
  assert.equal(clampSidebar(500, MAX), MAX);
});

test("닫힌 상태에서 오른쪽으로 끌면 펼쳐지고, 열린 상태에서 왼쪽으로 끌면 줄어든다", () => {
  assert.equal(draggedWidth(0, 120, MAX), 120);
  assert.equal(draggedWidth(0, -50, MAX), 0);
  assert.equal(draggedWidth(MAX, 300, MAX), MAX);
  assert.equal(draggedWidth(MAX, -100, MAX), 140);
});

test("놓은 자리가 40% 이상이면 열린 채로, 아니면 닫는다", () => {
  assert.equal(settleSidebar(MAX, MAX), true);
  assert.equal(settleSidebar(96, MAX), true);
  assert.equal(settleSidebar(95, MAX), false);
  assert.equal(settleSidebar(0, MAX), false);
});

test("4px 이하로 움직이면 끈 것이 아니라 누른 것이다", () => {
  assert.equal(isDrag(0), false);
  assert.equal(isDrag(-4), false);
  assert.equal(isDrag(5), true);
  assert.equal(isDrag(-9), true);
});

test("엿보기로 연 사이드바는 커서가 오른쪽 끝에서 여유 폭을 넘어 벗어날 때만 닫는다", () => {
  assert.equal(leftPeek(100, 176), false); // 사이드바 안
  assert.equal(leftPeek(176 + PEEK_LEAVE_MARGIN, 176), false); // 경계의 여유 폭 안
  assert.equal(leftPeek(176 + PEEK_LEAVE_MARGIN + 1, 176), true);
});

test("마우스를 대면 닫혀 있을 때만 엿보기로 열리고, 고정된 것은 그대로다", () => {
  assert.equal(nextSidebarMode("closed", "hover"), "peek");
  assert.equal(nextSidebarMode("peek", "hover"), "peek");
  assert.equal(nextSidebarMode("pinned", "hover"), "pinned");
});

test("커서가 멀어지면 엿보기만 닫히고 고정은 유지된다", () => {
  assert.equal(nextSidebarMode("peek", "leave"), "closed");
  assert.equal(nextSidebarMode("pinned", "leave"), "pinned");
  assert.equal(nextSidebarMode("closed", "leave"), "closed");
});

test("고정 버튼은 고정과 해제를 오가고, 해제하면 엿보기로 남는다", () => {
  assert.equal(nextSidebarMode("closed", "pin"), "pinned");
  assert.equal(nextSidebarMode("peek", "pin"), "pinned");
  assert.equal(nextSidebarMode("pinned", "pin"), "peek");
});

test("손잡이를 누르면 열려 있지 않을 때는 고정하고 고정이면 닫는다", () => {
  assert.equal(nextSidebarMode("closed", "handle"), "pinned");
  assert.equal(nextSidebarMode("peek", "handle"), "pinned");
  assert.equal(nextSidebarMode("pinned", "handle"), "closed");
});

test("Esc는 어느 상태에서든 닫는다", () => {
  for (const mode of ["closed", "peek", "pinned"] as const) assert.equal(nextSidebarMode(mode, "escape"), "closed");
});
