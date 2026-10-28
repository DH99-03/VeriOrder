import assert from "node:assert/strict";
import { test } from "node:test";
import { buildApiUrl } from "./apiUrl.ts";

test("로컬 서버 주소(CHAT_API_ORIGIN)가 가장 먼저고, 끝의 / 는 정리한다", () => {
  assert.equal(buildApiUrl("/api/chat", { chatApiOrigin: "http://localhost:8000/", appBaseUrl: "https://app.example", host: "evil.example" }), "http://localhost:8000/api/chat");
});

test("배포에서 정한 주소(APP_BASE_URL)가 있으면 요청 머리글(Host)을 믿지 않는다", () => {
  assert.equal(buildApiUrl("/api/mail_upload", { appBaseUrl: "https://veriorder.example", proto: "http", host: "attacker.example" }), "https://veriorder.example/api/mail_upload");
});

test("고정 주소가 하나도 없을 때만 요청 머리글로 만든다(개발용)", () => {
  assert.equal(buildApiUrl("/api/x", { proto: "https", host: "localhost:3200" }), "https://localhost:3200/api/x");
  assert.equal(buildApiUrl("/api/x", { host: "localhost:3200" }), "http://localhost:3200/api/x");
  assert.equal(buildApiUrl("/api/x", { appBaseUrl: "  ", host: "h" }), "http://h/api/x");
});
