import assert from "node:assert/strict";
import { test } from "node:test";
import { canOpen } from "./access.ts";
import { isGoogleConsentUrl, isMailNoticeCode, MAIL_NOTICES, startOutcomeFor, toConnectionView, toConnectionViews, type DbConnection } from "./mailConnect.ts";

const conn = (over: Partial<DbConnection> = {}): DbConnection => ({
  id: "c1",
  account_email: "demo@example.com",
  status: "connected",
  connected_at: "2026-10-28T01:00:00Z",
  last_checked_at: null,
  ...over,
});

test("주소의 ?gmail= 값은 정해 둔 코드일 때만 문구가 된다(주소에 실린 글자는 보이지 않는다)", () => {
  for (const code of ["connected", "denied", "invalid", "failed"]) assert.equal(isMailNoticeCode(code), true);
  for (const bad of ["<script>", "constructor", "__proto__", "toString", "", undefined, 1]) assert.equal(isMailNoticeCode(bad), false);
  assert.match(MAIL_NOTICES.invalid.text, /10분/);
});

test("서버가 주는 이동 주소는 구글 로그인 주소(https)일 때만 따른다", () => {
  assert.equal(isGoogleConsentUrl("https://accounts.google.com/o/oauth2/v2/auth?x=1"), true);
  for (const bad of ["http://accounts.google.com/x", "https://evil.example/accounts.google.com", "https://accounts.google.com.evil.example/", "javascript:alert(1)", "/relative", "", null, 3]) {
    assert.equal(isGoogleConsentUrl(bad), false, String(bad));
  }
});

test("연결 시작 응답: 200은 이동, 401·403은 각각, 그 밖과 이상한 주소는 실패 안내", () => {
  assert.deepEqual(startOutcomeFor(200, { url: "https://accounts.google.com/o/oauth2/v2/auth" }), { kind: "go", url: "https://accounts.google.com/o/oauth2/v2/auth" });
  assert.deepEqual(startOutcomeFor(200, { url: "https://evil.example/" }), { kind: "notice", code: "failed" });
  assert.deepEqual(startOutcomeFor(200, null), { kind: "notice", code: "failed" });
  assert.deepEqual(startOutcomeFor(401, null), { kind: "notice", code: "login" });
  assert.deepEqual(startOutcomeFor(403, null), { kind: "notice", code: "forbidden" });
  for (const s of [0, 404, 500, 502]) assert.deepEqual(startOutcomeFor(s, null), { kind: "notice", code: "failed" });
});

test("연결 상태 줄: 연결됨은 정상, 만료·해제는 다시 연결이 필요하고, 모르는 상태도 깨지지 않는다", () => {
  assert.deepEqual([toConnectionView(conn()).label, toConnectionView(conn()).needsReconnect], ["연결됨", false]);
  assert.equal(toConnectionView(conn({ status: "expired" })).label, "다시 연결해 주세요");
  assert.equal(toConnectionView(conn({ status: "expired" })).needsReconnect, true);
  assert.equal(toConnectionView(conn({ status: "revoked" })).needsReconnect, true);
  assert.equal(toConnectionView(conn({ status: "???" })).needsReconnect, true);
  assert.equal(toConnectionView(conn()).checkedAt, null);
});

test("다시 연결이 필요한 연결이 위, 같은 상태끼리는 최근 연결이 먼저", () => {
  const views = toConnectionViews([
    conn({ id: "a", connected_at: "2026-10-28T01:00:00Z" }),
    conn({ id: "b", connected_at: "2026-10-28T03:00:00Z" }),
    conn({ id: "c", status: "expired", connected_at: "2026-10-27T00:00:00Z" }),
  ]);
  assert.deepEqual(views.map((v) => v.id), ["c", "b", "a"]);
});

test("메일 연결 화면은 일반만 열 수 있다(회사 설정 아래 주소라 같은 권한을 따른다)", () => {
  assert.equal(canOpen("general", "/settings/mail"), true);
  assert.equal(canOpen("admin", "/settings/mail"), false);
  assert.equal(canOpen("executive", "/settings/mail"), false);
});

test("다른 계정이 이미 연결한 Gmail은 taken 코드로 알리고 문구는 해결 방법을 말한다", () => {
  assert.equal(isMailNoticeCode("taken"), true);
  assert.equal(MAIL_NOTICES.taken.urgent, true);
  assert.match(MAIL_NOTICES.taken.text, /이미 다른 계정이 연결/);
  assert.match(MAIL_NOTICES.taken.text, /해제/);
});
