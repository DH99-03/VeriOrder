import assert from "node:assert/strict";
import { test } from "node:test";
import { uploadResultFor } from "./uploadResult.ts";

test("성공은 접수, 이미 접수된 메일(duplicate)은 중복으로 안내한다", () => {
  assert.equal(uploadResultFor(200, { duplicate: false }), "accepted");
  assert.equal(uploadResultFor(200, { duplicate: true }), "duplicate");
  assert.equal(uploadResultFor(200, null), "accepted");
});

test("다른 담당자가 접수한 메일(409)은 따로 안내한다", () => {
  assert.equal(uploadResultFor(409, { error: "..." }), "taken");
});

test("형식·크기 오류는 invalid, 로그인·권한 문제는 각각, 나머지는 failed", () => {
  for (const s of [400, 413, 422]) assert.equal(uploadResultFor(s, null), "invalid");
  assert.equal(uploadResultFor(401, null), "login");
  assert.equal(uploadResultFor(403, null), "forbidden");
  for (const s of [404, 500, 502, 503]) assert.equal(uploadResultFor(s, null), "failed");
});
