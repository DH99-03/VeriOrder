import assert from "node:assert/strict";
import { test } from "node:test";
import { canOpen, firstScreen, landingFor, menuFor, parseRole, safeNext, tabsFor } from "./access.ts";

test("일반은 업무 화면을 열고 관리자 화면은 못 연다", () => {
  assert.equal(canOpen("general", "/inbox"), true);
  assert.equal(canOpen("general", "/inbox/abc"), true);
  assert.equal(canOpen("general", "/admin"), false);
});

test("경영은 분석만 열 수 있다", () => {
  assert.deepEqual(menuFor("executive").map((m) => m.path), ["/analysis"]);
  assert.equal(canOpen("executive", "/inbox"), false);
});

test("관리자는 관리자 화면만 열 수 있다", () => {
  assert.equal(canOpen("admin", "/admin"), true);
  assert.equal(canOpen("admin", "/inbox"), false);
});

test("목록에 없는 주소와 이름만 비슷한 주소는 막는다", () => {
  assert.equal(canOpen("general", "/inboxx"), false);
  assert.equal(canOpen("general", "/unknown"), false);
});

test("로그인 뒤 첫 화면은 역할마다 다르다", () => {
  assert.equal(firstScreen("general"), "/inbox");
  assert.equal(firstScreen("admin"), "/admin");
  assert.equal(firstScreen("executive"), "/analysis");
});

test("모르는 역할 값은 받지 않는다", () => {
  assert.equal(parseRole("root"), null);
  assert.equal(parseRole(undefined), null);
  assert.equal(parseRole("admin"), "admin");
});

test("더보기는 모든 역할이, 앱 화면 시연은 일반만 연다", () => {
  for (const role of ["general", "admin", "executive"] as const) assert.equal(canOpen(role, "/more"), true);
  assert.equal(canOpen("general", "/app-demo"), true);
  assert.equal(canOpen("executive", "/app-demo"), false);
  assert.equal(canOpen("admin", "/app-demo"), false);
  assert.equal(canOpen("executive", "/home"), false);
  assert.equal(canOpen("general", "/home"), true);
});

test("폰 하단 탭: 일반 5칸, 경영·관리자는 자기 화면과 더보기", () => {
  assert.deepEqual(tabsFor("general").map((t) => t.label), ["홈", "접수함", "승인", "주문", "더보기"]);
  assert.deepEqual(tabsFor("executive").map((t) => t.path), ["/analysis", "/more"]);
  assert.deepEqual(tabsFor("admin").map((t) => t.path), ["/admin", "/more"]);
  // 탭에 나오는 화면은 그 역할이 실제로 열 수 있어야 한다
  for (const role of ["general", "admin", "executive"] as const) for (const t of tabsFor(role)) assert.equal(canOpen(role, t.path), true, `${role} ${t.path}`);
});

test("웹 사이드바에는 홈이 없고, 폰에서만 일반이 홈에서 시작한다", () => {
  assert.equal(menuFor("general").some((m) => m.path === "/home"), false);
  assert.equal(canOpen("general", "/home"), true);
  assert.equal(landingFor("general", false), "/inbox");
  assert.equal(landingFor("general", true), "/home");
  assert.equal(landingFor("executive", true), "/analysis");
  assert.equal(landingFor("admin", true), "/admin");
});

test("로그인 뒤 이동 주소는 같은 사이트 경로만 허용한다", () => {
  assert.equal(safeNext("/inbox"), "/inbox");
  assert.equal(safeNext("/orders?o=ord-5"), "/orders?o=ord-5");
  for (const bad of ["//evil.example", "https://evil.example", "inbox", "/\\evil.example", undefined, 3]) assert.equal(safeNext(bad), "/");
  assert.equal(safeNext("https://evil.example", "/login"), "/login");
});
