import assert from "node:assert/strict";
import { test } from "node:test";
import { canOpen, firstScreen, menuFor, parseRole, safeNext } from "./access.ts";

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

test("로그인 뒤 이동 주소는 같은 사이트 경로만 허용한다", () => {
  assert.equal(safeNext("/inbox"), "/inbox");
  assert.equal(safeNext("/orders?o=ord-5"), "/orders?o=ord-5");
  for (const bad of ["//evil.example", "https://evil.example", "inbox", "/\\evil.example", undefined, 3]) assert.equal(safeNext(bad), "/");
  assert.equal(safeNext("https://evil.example", "/login"), "/login");
});
