import assert from "node:assert/strict";
import { test } from "node:test";
import { clampSidebar, draggedWidth, isDrag, settleSidebar } from "./sidebar.ts";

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
