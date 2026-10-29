import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

// 챗봇 서버 동작은 로그인 토큰을 /api/chat으로 보낸다. 그 주소를 요청 머리글(Host)로 만들면 머리글을 속여 토큰을 엉뚱한 곳으로 보낼 수 있다.
// 주소는 고정 주소를 먼저 쓰는 공용 함수(apiUrl, infra/apiOrigin.ts)로만 만든다. 이 시험은 actions.ts가 머리글을 직접 읽지 않는지 본다.
const source = readFileSync(new URL("./actions.ts", import.meta.url), "utf8");

test("챗봇은 서버 함수 주소를 공용 apiUrl로만 만든다", () => {
  assert.match(source, /apiUrl\(\s*"\/api\/chat"\s*\)/);
});

test("챗봇은 요청 머리글(Host, x-forwarded-*)로 주소를 만들지 않는다", () => {
  assert.doesNotMatch(source, /next\/headers["']\s*;?[^]*\bheaders\b\s*\}/, "headers를 next/headers에서 가져오면 안 된다");
  assert.doesNotMatch(source, /headers\(\)/);
  assert.doesNotMatch(source, /get\(\s*["'](host|x-forwarded)/i);
});
