import assert from "node:assert/strict";
import { test } from "node:test";
import { ACCESS_TOKEN_COOKIE, accessTokenCookieOptions, accessTokenMaxAge } from "./accessTokenCookie.ts";

test("쿠키 이름은 챗봇 서버가 읽는 이름과 같다", () => {
  assert.equal(ACCESS_TOKEN_COOKIE, "sb-access-token");
});

test("남은 시간은 끝나는 시각에서 지금을 뺀 초이고, 모르거나 지났으면 안전하게 돌려준다", () => {
  assert.equal(accessTokenMaxAge(2000, 1000), 1000);
  assert.equal(accessTokenMaxAge(1000.9, 1000), 0);
  assert.equal(accessTokenMaxAge(900, 1000), 0);
  assert.equal(accessTokenMaxAge(undefined, 1000), 3600);
  assert.equal(accessTokenMaxAge(null, 1000), 3600);
  assert.equal(accessTokenMaxAge(Number.NaN, 1000), 3600);
});

test("쿠키는 항상 httpOnly이고 운영에서만 secure다", () => {
  const prod = accessTokenCookieOptions(60, true);
  assert.deepEqual(prod, { httpOnly: true, sameSite: "lax", path: "/", secure: true, maxAge: 60 });
  assert.equal(accessTokenCookieOptions(60, false).secure, false);
  assert.equal(accessTokenCookieOptions(60, false).httpOnly, true);
});
