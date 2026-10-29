import assert from "node:assert/strict";
import { test } from "node:test";
import { ApiOriginError, buildApiUrl } from "./apiUrl.ts";

test("로컬 서버 주소(CHAT_API_ORIGIN)가 가장 먼저고, 끝의 / 는 정리한다", () => {
  assert.equal(buildApiUrl("/api/chat", { chatApiOrigin: "http://localhost:8000/", appBaseUrl: "https://app.example", host: "evil.example" }), "http://localhost:8000/api/chat");
});

test("배포에서 정한 주소(APP_BASE_URL)가 있으면 요청 머리글(Host)을 믿지 않는다", () => {
  assert.equal(buildApiUrl("/api/mail_upload", { appBaseUrl: "https://veriorder.example", proto: "http", host: "attacker.example" }), "https://veriorder.example/api/mail_upload");
});

test("APP_BASE_URL이 없어도 Vercel이 넣어 주는 운영 주소를 먼저 쓴다(머리글은 안 믿는다)", () => {
  assert.equal(buildApiUrl("/api/x", { vercelProductionUrl: "veriorder.vercel.app", vercelUrl: "veriorder-abc.vercel.app", production: true, host: "attacker.example" }), "https://veriorder.vercel.app/api/x");
  assert.equal(buildApiUrl("/api/x", { vercelUrl: "veriorder-abc.vercel.app", production: true, host: "attacker.example" }), "https://veriorder-abc.vercel.app/api/x");
});

test("운영인데 고정 주소가 하나도 없으면 머리글로 만들지 않고 오류로 멈춘다", () => {
  assert.throws(() => buildApiUrl("/api/x", { production: true, proto: "https", host: "attacker.example" }), ApiOriginError);
});

test("고정 주소가 하나도 없고 운영이 아닐 때만(개발용) 요청 머리글로 만든다", () => {
  assert.equal(buildApiUrl("/api/x", { proto: "https", host: "localhost:3200" }), "https://localhost:3200/api/x");
  assert.equal(buildApiUrl("/api/x", { host: "localhost:3200" }), "http://localhost:3200/api/x");
  assert.equal(buildApiUrl("/api/x", { appBaseUrl: "  ", host: "h" }), "http://h/api/x");
});

test("고정 주소가 잘못 적혀 있으면 토큰을 보내기 전에 오류로 멈추고 값은 문구에 넣지 않는다", () => {
  for (const bad of ["veriorder.example", "ftp://x.example", "https://x.example/api", "https://x.example?a=1", "not a url"]) {
    assert.throws(() => buildApiUrl("/api/x", { appBaseUrl: bad }), (error) => error instanceof ApiOriginError && !error.message.includes(bad), bad);
  }
});
