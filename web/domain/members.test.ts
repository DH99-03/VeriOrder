import assert from "node:assert/strict";
import { test } from "node:test";
import { changeRole, countBy, wouldRemoveLastAdmin, type Member } from "./members.ts";

const m = (id: string, role: Member["role"]): Member => ({ id, name: id, email: `${id}@sample.example`, role, joinedAt: "2026-10-28T00:00:00.000Z" });

test("역할을 바꾸면 그 회원만 바뀐다", () => {
  const result = changeRole([m("a", "admin"), m("b", "general")], "b", "executive");
  assert.equal(result.error, null);
  assert.deepEqual(result.members.map((x) => x.role), ["admin", "executive"]);
});

test("마지막 관리자는 낮출 수 없다", () => {
  const result = changeRole([m("a", "admin"), m("b", "general")], "a", "general");
  assert.equal(result.error, "마지막 관리자는 다른 역할로 바꿀 수 없습니다");
  assert.equal(result.members[0].role, "admin");
});

test("관리자가 둘이면 한 명은 낮출 수 있다", () => {
  assert.equal(changeRole([m("a", "admin"), m("b", "admin")], "a", "general").error, null);
});

test("없는 회원은 바꾸지 않는다", () => {
  assert.equal(changeRole([m("a", "admin")], "zzz", "general").error, "회원을 찾을 수 없습니다");
});

test("집계는 항목별로 센다", () => {
  assert.deepEqual(countBy(["x", "y", "x"], (v) => v), { x: 2, y: 1 });
});

test("마지막 관리자를 낮추는 경우만 막는다(관리자 수는 따로 센 값을 받는다)", () => {
  assert.equal(wouldRemoveLastAdmin("admin", "general", 1), true);
  assert.equal(wouldRemoveLastAdmin("admin", "general", 2), false);
  assert.equal(wouldRemoveLastAdmin("admin", "admin", 1), false);
  assert.equal(wouldRemoveLastAdmin("general", "executive", 1), false);
});
